import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const root = process.env.ROOT_DIR;
const api = "http://127.0.0.1:18080";
const web = process.env.UI_BASE_URL || "http://127.0.0.1:8848";
const suffix = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
const kbName = `复制导出-${suffix}`;
const question = `导出${suffix}：正式员工年假多少天？请引用资料。`;
const username = `export_${suffix.replaceAll("-", "_")}`;
const password = "Export-Test-123";
let browser;
let kbID = "";
let otherUserID = 0;
const errors = [];

async function login(name, secret) {
  const captcha = await (await fetch(`${api}/api/v1/system/captcha`)).json();
  const result = await (
    await fetch(`${api}/api/v1/system/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: name,
        password: secret,
        captchaId: captcha.data.captchaId,
        captchaCode: "0000"
      })
    })
  ).json();
  if (result.code !== 200) throw new Error(result.message || "登录失败");
  return result.data.token;
}
const token = await login("admin", "admin123");
const headers = { Authorization: `Bearer ${token}`, "Content-Type": "application/json" };
async function request(route, options = {}) {
  const requestHeaders = { ...headers, ...(options.headers || {}) };
  if (options.body instanceof FormData) delete requestHeaders["Content-Type"];
  const response = await fetch(`${api}${route}`, { ...options, headers: requestHeaders });
  const body = await response.json();
  if (!response.ok) throw new Error(`${response.status} ${body.message || route}`);
  return body;
}

const kb = await request("/api/v1/knowledge-bases", {
  method: "POST",
  body: JSON.stringify({ name: kbName, description: "复制与会话导出验收" })
});
kbID = kb.id;
const content = "# 员工手册\n\n## 休假\n\n正式员工每年带薪年假十五天。";
const form = new FormData();
form.append("file", new Blob([content], { type: "text/markdown" }), "员工手册.md");
await request(`/api/v1/knowledge-bases/${kbID}/documents`, {
  method: "POST",
  headers: {
    Authorization: `Bearer ${token}`,
    "Idempotency-Key": `export-${suffix}`
  },
  body: form
});
let documentID = "";
for (let attempt = 0; attempt < 90; attempt++) {
  const result = await request(`/api/v1/knowledge-bases/${kbID}/documents`);
  documentID = result.items[0]?.id || "";
  if (result.items[0]?.status === "ready") break;
  if (result.items[0]?.status === "failed") throw new Error(result.items[0].failure_reason);
  await new Promise(resolve => setTimeout(resolve, 1000));
}
if (!documentID) throw new Error("文档索引失败");

const roles = await request("/api/v1/system/roles/options");
const normalRole = roles.data.find(item => item.roleCode === "user" || item.roleName === "普通用户");
if (!normalRole) throw new Error("缺少普通用户角色");
const createdUser = await request("/api/v1/system/users", {
  method: "POST",
  body: JSON.stringify({ username, password, nickname: "导出权限验收", roleId: normalRole.id, status: 1 })
});
otherUserID = createdUser.data;
const otherToken = await login(username, password);

try {
  browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
  const context = await browser.newContext({
    viewport: { width: 1440, height: 900 },
    permissions: ["clipboard-read", "clipboard-write"]
  });
  const page = await context.newPage();
  await page.emulateMedia({ reducedMotion: "reduce" });
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => {
    if (message.type() === "error") errors.push(message.text());
  });
  await page.goto(`${web}/#/login`);
  await page.getByPlaceholder("请输入账号").fill("admin");
  await page.getByPlaceholder("请输入密码").fill("admin123");
  await page.getByPlaceholder("请输入验证码").fill("0000");
  await page.getByRole("button", { name: "登录", exact: true }).click();
  await page.waitForURL(/welcome/, { timeout: 30000 });
  await page.goto(`${web}/#/chat/workbench`);
  await page.locator(".pdl-chat-header .el-select").click();
  await page.getByRole("option", { name: kbName, exact: true }).click();
  await page.getByPlaceholder("输入你的问题").fill(question);
  await page.getByRole("button", { name: "发送", exact: true }).click();
  await page.getByRole("button", { name: "[1] 查看来源" }).waitFor({ timeout: 60000 });

  const conversations = await request("/api/v1/conversations");
  const conversationID = conversations.items[0].id;
  const messageResult = await request(`/api/v1/conversations/${conversationID}/messages`);
  const assistant = messageResult.items.find(item => item.role === "assistant");
  if (!assistant?.content) throw new Error("真实回答为空");
  await page.getByRole("button", { name: "复制回答", exact: true }).click();
  const clipboard = await page.evaluate(() => navigator.clipboard.readText());
  if (clipboard !== assistant.content) throw new Error("复制回答与真实回答不一致");

  await page.reload();
  await page.goto(`${web}/#/chat/workbench`);
  await page.locator(".pdl-conversation-item").filter({ hasText: `导出${suffix}` }).click();
  await page.waitForFunction(expected => {
    const answer = document.querySelector(".pdl-message.is-assistant .pdl-assistant-content");
    const content = answer?.cloneNode(true);
    if (!(content instanceof HTMLElement)) return false;
    content
      .querySelectorAll(".pdl-message-feedback, .pdl-message-outcome, .pdl-generation-status, .pdl-generation-cursor")
      .forEach(element => element.remove());
    return content.textContent?.replace(/\s/g, "") === expected.replace(/\s/g, "");
  }, assistant.content);
  const downloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "导出 Markdown" }).click();
  const download = await downloadPromise;
  const markdown = fs.readFileSync(await download.path(), "utf8");
  if (
    !markdown.includes(question) ||
    !markdown.includes(assistant.content) ||
    !markdown.includes("员工手册.md") ||
    !markdown.includes("正式员工每年带薪年假十五天") ||
    markdown.includes("request_id") ||
    markdown.includes(assistant.id)
  ) {
    throw new Error("Markdown 内容、历史来源或内部字段过滤不符合要求");
  }
  if (!download.suggestedFilename().endsWith(".md")) throw new Error("导出文件扩展名错误");

  await page.setViewportSize({ width: 375, height: 812 });
  const mobileDownloadPromise = page.waitForEvent("download");
  await page.getByRole("button", { name: "导出会话" }).click();
  const mobileDownload = await mobileDownloadPromise;
  if (!mobileDownload.suggestedFilename().endsWith(".md")) throw new Error("移动端导出失败");

  const forbidden = await fetch(`${api}/api/v1/conversations/${conversationID}/export`, {
    headers: { Authorization: `Bearer ${otherToken}` }
  });
  if (forbidden.status !== 403) throw new Error("非会话所有者导出未被拒绝");
  await request(`/api/v1/documents/${documentID}/enabled`, {
    method: "PATCH",
    body: JSON.stringify({ enabled: false })
  });
  const revoked = await request(`/api/v1/conversations/${conversationID}/export`);
  if (revoked.messages.some(item => item.citations?.length)) {
    throw new Error("停用文档来源仍进入导出");
  }
  if (errors.length) throw new Error(errors.join(" | "));

  const assets = path.join(root, "docs/acceptance/assets");
  fs.mkdirSync(assets, { recursive: true });
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.screenshot({ path: path.join(assets, "PRODUCT-conversation-export.png"), fullPage: true });
  const evidence = {
    passed: true,
    clipboard_exact_match: true,
    historical_reload_export: true,
    markdown_sources: true,
    internal_fields_excluded: true,
    mobile_export: true,
    non_owner_status: forbidden.status,
    disabled_citations_filtered: true,
    filename: download.suggestedFilename()
  };
  fs.writeFileSync(
    path.join(root, "docs/acceptance/PRODUCT-conversation-export.json"),
    JSON.stringify(evidence, null, 2)
  );
  console.log("PASS answer copy and conversation Markdown export", evidence);
} catch (error) {
  if (browser) {
    const pages = browser.contexts().flatMap(context => context.pages());
    if (pages[0]) await pages[0].screenshot({ path: "/tmp/pdl-export-failure.png", fullPage: true });
  }
  console.error("EXPORT_BROWSER_ERRORS", errors);
  throw error;
} finally {
  if (browser) await browser.close();
  if (otherUserID) await request(`/api/v1/system/users/${otherUserID}`, { method: "DELETE" }).catch(() => {});
  if (kbID) await request(`/api/v1/knowledge-bases/${kbID}`, { method: "DELETE" }).catch(() => {});
}

import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const root = process.env.ROOT_DIR;
const api = "http://127.0.0.1:18080";
const web = process.env.UI_BASE_URL || "http://127.0.0.1:8848";
const suffix = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
const kbName = `用量面板-${suffix}`;
let browser;
let kbID = "";
const errors = [];

async function login() {
  const captcha = await (await fetch(`${api}/api/v1/system/captcha`)).json();
  const result = await (
    await fetch(`${api}/api/v1/system/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: "admin",
        password: "admin123",
        captchaId: captcha.data.captchaId,
        captchaCode: "0000"
      })
    })
  ).json();
  if (result.code !== 200) throw new Error(result.message || "登录失败");
  return result.data.token;
}
const token = await login();
const headers = {
  Authorization: `Bearer ${token}`,
  "Content-Type": "application/json"
};
async function request(route, options = {}) {
  const requestHeaders = { ...headers, ...(options.headers || {}) };
  if (options.body instanceof FormData) delete requestHeaders["Content-Type"];
  const response = await fetch(`${api}${route}`, {
    ...options,
    headers: requestHeaders
  });
  const body = await response.json();
  if (!response.ok)
    throw new Error(`${response.status} ${body.message || route}`);
  return body;
}
const kb = await request("/api/v1/knowledge-bases", {
  method: "POST",
  body: JSON.stringify({ name: kbName, description: "真实用量和存储聚合验收" })
});
kbID = kb.id;
const content = "# 员工手册\n\n## 休假\n\n正式员工每年带薪年假十五天。\n";
const form = new FormData();
form.append(
  "file",
  new Blob([content], { type: "text/markdown" }),
  "员工手册.md"
);
await request(`/api/v1/knowledge-bases/${kbID}/documents`, {
  method: "POST",
  headers: {
    Authorization: `Bearer ${token}`,
    "Idempotency-Key": `usage-${suffix}`
  },
  body: form
});
for (let attempt = 0; attempt < 90; attempt++) {
  const documents = await request(`/api/v1/knowledge-bases/${kbID}/documents`);
  if (documents.items[0]?.status === "ready") break;
  if (documents.items[0]?.status === "failed")
    throw new Error(documents.items[0].failure_reason);
  await new Promise(resolve => setTimeout(resolve, 1000));
}

try {
  browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
  const page = await browser.newPage({
    viewport: { width: 1440, height: 900 }
  });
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
  await page
    .getByPlaceholder("输入你的问题")
    .fill("正式员工年假多少天？请引用资料。");
  await page.getByRole("button", { name: "发送", exact: true }).click();
  await page
    .getByRole("button", { name: "[1] 查看来源" })
    .waitFor({ timeout: 60000 });

  const report = await request("/api/v1/observability/usage");
  if (!/^\d{4}-\d{2}$/.test(report.month)) throw new Error("月份统计口径缺失");
  if (
    report.documents.total < 1 ||
    report.storage.original_bytes < Buffer.byteLength(content)
  ) {
    throw new Error("文档或逻辑原件存储聚合错误");
  }
  if (
    report.storage.postgres_bytes <= 0 ||
    report.storage.disk.total_bytes <= 0
  ) {
    throw new Error("物理存储数据无效");
  }
  const chat = report.providers.find(
    item => item.provider === "aliyun" && item.model === "qwen3.7-flash"
  );
  if (!chat || chat.requests < 1)
    throw new Error("真实 Chat Provider 未进入聚合");
  if (chat.chat_input_tokens === 0 && chat.missing_chat_fields === 0) {
    throw new Error("Chat 未返回用量却显示为精确零值");
  }
  const embedding = report.providers.find(
    item => item.provider === "aliyun" && item.model === "text-embedding-v4"
  );
  if (!embedding || embedding.embedding_tokens <= 0) {
    throw new Error("真实 Embedding Token 未进入聚合");
  }
  for (const item of report.providers) {
    if (
      (item.missing_chat_fields || item.missing_embedding_fields) &&
      item.complete
    ) {
      throw new Error("缺失用量被错误标记为完整");
    }
  }
  const unauthorized = await fetch(`${api}/api/v1/observability/usage`);
  if (unauthorized.status !== 401) throw new Error("未认证用量查询未被拒绝");

  await page.goto(`${web}/#/evaluation`);
  await page.getByRole("tab", { name: "用量与存储" }).click();
  await page.getByText("原件逻辑存储", { exact: true }).waitFor();
  await page.getByText("PostgreSQL 实际大小", { exact: true }).waitFor();
  await page.getByText("text-embedding-v4", { exact: true }).first().waitFor();
  for (const width of [1440, 1024, 768]) {
    await page.setViewportSize({ width, height: 900 });
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    );
    if (overflow) throw new Error(`用量面板 ${width}px 横向溢出`);
  }
  await page.setViewportSize({ width: 1440, height: 900 });
  const assets = path.join(root, "docs/acceptance/assets");
  fs.mkdirSync(assets, { recursive: true });
  await page.screenshot({
    path: path.join(assets, "PRODUCT-usage-storage.png"),
    fullPage: true
  });
  if (errors.length) throw new Error(errors.join(" | "));
  const evidence = {
    passed: true,
    month: report.month,
    document_total: report.documents.total,
    original_bytes: report.storage.original_bytes,
    postgres_bytes: report.storage.postgres_bytes,
    chat_provider: chat.provider,
    chat_model: chat.model,
    chat_input_tokens: chat.chat_input_tokens,
    chat_output_tokens: chat.chat_output_tokens,
    chat_missing_fields: chat.missing_chat_fields,
    embedding_tokens: embedding.embedding_tokens,
    missing_usage_marked: report.providers.some(item => !item.complete),
    unauthenticated_status: unauthorized.status,
    viewports: [1440, 1024, 768]
  };
  fs.writeFileSync(
    path.join(root, "docs/acceptance/PRODUCT-usage-storage.json"),
    JSON.stringify(evidence, null, 2)
  );
  console.log("PASS real usage and storage panel", evidence);
} catch (error) {
  if (browser) {
    const pages = browser.contexts().flatMap(context => context.pages());
    if (pages[0])
      await pages[0].screenshot({
        path: "/tmp/pdl-usage-failure.png",
        fullPage: true
      });
  }
  console.error("USAGE_BROWSER_ERRORS", errors);
  throw error;
} finally {
  if (browser) await browser.close();
  if (kbID)
    await request(`/api/v1/knowledge-bases/${kbID}`, {
      method: "DELETE"
    }).catch(() => {});
}

import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const root = process.env.ROOT_DIR;
const fixtures =
  process.env.ORIGINAL_FIXTURE_DIR || "/tmp/pdl-original-fixtures";
const api = "http://127.0.0.1:18080";
const web = process.env.UI_BASE_URL || "http://127.0.0.1:8848";
const suffix = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
const kbName = `原文访问-${suffix}`;
const username = `original_${suffix.replaceAll("-", "_")}`;
const password = "Original-Test-123";
let browser;
let otherUserID = 0;
let kbID = "";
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
  body: JSON.stringify({ name: kbName, description: "原件预览与权限验收" })
});
kbID = kb.id;
const documents = {};
for (const [filename, mime] of [
  ["员工手册.md", "text/markdown"],
  ["产品手册.pdf", "application/pdf"],
  [
    "员工手册.docx",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
  ]
]) {
  const form = new FormData();
  form.append(
    "file",
    new Blob([fs.readFileSync(path.join(fixtures, filename))], { type: mime }),
    filename
  );
  const uploaded = await request(`/api/v1/knowledge-bases/${kbID}/documents`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Idempotency-Key": `${Buffer.from(filename).toString("hex")}-${suffix}`
    },
    body: form
  });
  documents[filename] = uploaded.document_id;
}
let ready = false;
for (let attempt = 0; attempt < 120; attempt++) {
  const result = await request(`/api/v1/knowledge-bases/${kbID}/documents`);
  if (result.items.every(item => item.status === "ready")) {
    ready = true;
    break;
  }
  if (result.items.some(item => item.status === "failed")) {
    throw new Error(
      result.items.map(item => item.failure_reason || item.filename).join(" | ")
    );
  }
  await new Promise(resolve => setTimeout(resolve, 1000));
}
if (!ready) throw new Error("三种格式文档未及时就绪");

const direct = await fetch(
  `${api}/api/v1/documents/${documents["员工手册.md"]}/original`,
  {
    headers: { Authorization: `Bearer ${token}` }
  }
);
const directText = await direct.text();
if (
  direct.status !== 200 ||
  !directText.includes("这一段用于验证全文预览") ||
  direct.headers.get("x-content-type-options") !== "nosniff" ||
  direct.headers.get("cache-control") !== "private, no-store" ||
  !direct.headers.get("content-disposition")?.includes("inline")
) {
  throw new Error("原件内容或安全响应头不符合契约");
}
const unauthenticated = await fetch(
  `${api}/api/v1/documents/${documents["员工手册.md"]}/original`
);
if (unauthenticated.status !== 401) throw new Error("未认证原件访问未被拒绝");
const pdfResponse = await fetch(
  `${api}/api/v1/documents/${documents["产品手册.pdf"]}/original`,
  { headers: { Authorization: `Bearer ${token}` } }
);
const pdfBytes = Buffer.from(await pdfResponse.arrayBuffer());
if (
  pdfResponse.status !== 200 ||
  pdfBytes.subarray(0, 5).toString() !== "%PDF-"
) {
  throw new Error("PDF 原件内容无效");
}

const roles = await request("/api/v1/system/roles/options");
const normalRole = roles.data.find(
  item => item.roleCode === "user" || item.roleName === "普通用户"
);
if (!normalRole) throw new Error("缺少普通用户角色");
const createdUser = await request("/api/v1/system/users", {
  method: "POST",
  body: JSON.stringify({
    username,
    password,
    nickname: "原文无权限验收",
    roleId: normalRole.id,
    status: 1
  })
});
otherUserID = createdUser.data;
const otherToken = await login(username, password);
const forbidden = await fetch(
  `${api}/api/v1/documents/${documents["员工手册.md"]}/original`,
  { headers: { Authorization: `Bearer ${otherToken}` } }
);
if (forbidden.status !== 403) throw new Error("非知识库成员原件访问未被拒绝");

try {
  const launchOptions = { headless: true, args: ["--no-sandbox"] };
  if (process.env.CHROMIUM_EXECUTABLE_PATH) {
    launchOptions.executablePath = process.env.CHROMIUM_EXECUTABLE_PATH;
  }
  browser = await chromium.launch(launchOptions);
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
  await page.getByRole("button", { name: "[1] 查看来源" }).click();
  await page.getByRole("button", { name: "查看原文", exact: true }).click();
  const citationDialog = page.getByRole("dialog", { name: "员工手册.md" });
  await citationDialog
    .getByText("这一段用于验证全文预览", { exact: false })
    .waitFor();
  await citationDialog
    .locator(".el-dialog__footer")
    .getByRole("button", { name: "关闭", exact: true })
    .click();

  await page.goto(`${web}/#/knowledge/detail/${kbID}`);
  await page
    .getByRole("row", { name: /员工手册\.md/ })
    .getByRole("button", { name: "原文" })
    .click();
  const markdownDialog = page.getByRole("dialog", { name: "员工手册.md" });
  await markdownDialog
    .getByText("这一段用于验证全文预览", { exact: false })
    .waitFor();
  const downloadPromise = page.waitForEvent("download");
  await markdownDialog.getByRole("button", { name: "下载原文" }).click();
  const download = await downloadPromise;
  if (download.suggestedFilename() !== "员工手册.md") {
    throw new Error("下载文件名不正确");
  }
  const assets = path.join(root, "docs/acceptance/assets");
  fs.mkdirSync(assets, { recursive: true });
  await page.screenshot({
    path: path.join(assets, "PRODUCT-original-markdown.png"),
    fullPage: true
  });
  await markdownDialog
    .locator(".el-dialog__footer")
    .getByRole("button", { name: "关闭" })
    .click();

  await page
    .getByRole("row", { name: /产品手册\.pdf/ })
    .getByRole("button", { name: "原文" })
    .click();
  const pdfDialog = page.getByRole("dialog", { name: "产品手册.pdf" });
  await pdfDialog.locator("iframe.pdl-original-frame").waitFor();
  const pdfSource = await pdfDialog.locator("iframe").getAttribute("src");
  if (!pdfSource?.startsWith("blob:"))
    throw new Error("PDF 未使用本地授权内容预览");
  await page.waitForTimeout(1500);
  await page.screenshot({
    path: path.join(assets, "PRODUCT-original-pdf.png"),
    fullPage: true
  });
  await pdfDialog
    .locator(".el-dialog__footer")
    .getByRole("button", { name: "关闭" })
    .click();

  await page
    .getByRole("row", { name: /员工手册\.docx/ })
    .getByRole("button", { name: "原文" })
    .click();
  const docxDialog = page.getByRole("dialog", { name: "员工手册.docx" });
  await docxDialog
    .getByText("此格式暂不支持在线预览", { exact: false })
    .waitFor();
  await docxDialog
    .locator(".el-dialog__footer")
    .getByRole("button", { name: "关闭" })
    .click();

  await request(`/api/v1/documents/${documents["员工手册.md"]}/enabled`, {
    method: "PATCH",
    body: JSON.stringify({ enabled: false })
  });
  const disabled = await fetch(
    `${api}/api/v1/documents/${documents["员工手册.md"]}/original`,
    { headers: { Authorization: `Bearer ${token}` } }
  );
  if (disabled.status !== 403) throw new Error("停用文档原件仍可读取");
  if (errors.length) throw new Error(errors.join(" | "));
  const evidence = {
    passed: true,
    markdown_full_text: true,
    markdown_download: "员工手册.md",
    pdf_blob_preview: true,
    pdf_file_header: true,
    docx_download_fallback: true,
    citation_original_entry: true,
    response_security_headers: true,
    unauthenticated_status: unauthenticated.status,
    non_member_status: forbidden.status,
    disabled_status: disabled.status
  };
  fs.writeFileSync(
    path.join(root, "docs/acceptance/PRODUCT-original-access.json"),
    JSON.stringify(evidence, null, 2)
  );
  console.log("PASS original preview/download and authorization", evidence);
} catch (error) {
  if (browser) {
    const pages = browser.contexts().flatMap(context => context.pages());
    if (pages[0])
      await pages[0].screenshot({
        path: "/tmp/pdl-original-failure.png",
        fullPage: true
      });
  }
  console.error("ORIGINAL_BROWSER_ERRORS", errors);
  throw error;
} finally {
  if (browser) await browser.close();
  if (otherUserID) {
    await request(`/api/v1/system/users/${otherUserID}`, {
      method: "DELETE"
    }).catch(() => {});
  }
  if (kbID) {
    await request(`/api/v1/knowledge-bases/${kbID}`, {
      method: "DELETE"
    }).catch(() => {});
  }
}

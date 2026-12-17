import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const root = process.env.ROOT_DIR;
const fixtures = process.env.VERSION_FIXTURE_DIR || "/tmp/pdl-version-fixtures";
const api = "http://127.0.0.1:18080";
const web = process.env.UI_BASE_URL || "http://127.0.0.1:8848";
const suffix = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
const kbName = `文档版本-${suffix}`;
const question = `版本验收${suffix}：正式员工年假多少天？请引用资料。`;
const newQuestion = "正式员工年假多少天？请引用资料。";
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
function uploadForm(filename) {
  const form = new FormData();
  form.append(
    "file",
    new Blob([fs.readFileSync(path.join(fixtures, filename))], {
      type: "text/markdown"
    }),
    filename
  );
  return form;
}
async function documents() {
  return (await request(`/api/v1/knowledge-bases/${kbID}/documents`)).items[0];
}
async function waitCurrent(version) {
  for (let attempt = 0; attempt < 120; attempt++) {
    const document = await documents();
    if (document.current_version === version && document.status === "ready")
      return document;
    if (version > 1 && document.failure_reason)
      throw new Error(document.failure_reason);
    await new Promise(resolve => setTimeout(resolve, 1000));
  }
  throw new Error(`版本 ${version} 未及时就绪`);
}

const kb = await request("/api/v1/knowledge-bases", {
  method: "POST",
  body: JSON.stringify({ name: kbName, description: "文档替换与历史引用验收" })
});
kbID = kb.id;
await request(`/api/v1/knowledge-bases/${kbID}/documents`, {
  method: "POST",
  headers: {
    Authorization: `Bearer ${token}`,
    "Idempotency-Key": `version-v1-${suffix}`
  },
  body: uploadForm("员工手册-v1.md")
});
await waitCurrent(1);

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
  await page.getByPlaceholder("输入你的问题").fill(question);
  await page.getByRole("button", { name: "发送", exact: true }).click();
  await page
    .getByRole("button", { name: "[1] 查看来源" })
    .waitFor({ timeout: 60000 });

  await page.goto(`${web}/#/knowledge/detail/${kbID}`);
  let row = page.getByRole("row", { name: /员工手册-v1\.md/ });
  await row.getByRole("button", { name: "新版本" }).click();
  await page.getByText("成功后才会切换当前版本", { exact: false }).waitFor();
  const failureForm = new FormData();
  failureForm.append(
    "file",
    new Blob([fs.readFileSync(path.join(fixtures, "扫描件.pdf"))], {
      type: "application/pdf"
    }),
    "扫描件.pdf"
  );
  await page
    .getByLabel("选择文档")
    .setInputFiles(path.join(fixtures, "扫描件.pdf"));
  await page.getByRole("button", { name: "上传", exact: true }).click();
  await page
    .getByText("扫描件或无文本 PDF 不支持", { exact: false })
    .waitFor({ timeout: 60000 });
  const afterFailure = await documents();
  if (afterFailure.current_version !== 1 || afterFailure.status !== "ready") {
    throw new Error("新版本失败后旧版本没有继续服务");
  }

  row = page.getByRole("row", { name: /员工手册-v1\.md/ });
  await row.getByRole("button", { name: "新版本" }).click();
  await page
    .getByLabel("选择文档")
    .setInputFiles(path.join(fixtures, "员工手册-v2.md"));
  const versionResponsePromise = page.waitForResponse(
    response =>
      response.url().includes("/versions") &&
      response.request().method() === "POST"
  );
  await page.getByRole("button", { name: "上传", exact: true }).click();
  const versionResponse = await versionResponsePromise;
  const versionResult = await versionResponse.json();
  const idempotencyKey = versionResponse.request().headers()["idempotency-key"];
  if (!idempotencyKey) throw new Error("未捕获新版本幂等键");
  await waitCurrent(versionResult.version);
  await page.getByRole("row", { name: /员工手册-v2\.md/ }).waitFor();

  const repeated = await request(
    `/api/v1/documents/${afterFailure.id}/versions`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Idempotency-Key": idempotencyKey
      },
      body: uploadForm("员工手册-v2.md")
    }
  );
  if (
    repeated.document_version_id !== versionResult.document_version_id ||
    repeated.version !== versionResult.version
  ) {
    throw new Error("重复请求创建了不同版本");
  }
  const duplicate = await fetch(
    `${api}/api/v1/documents/${afterFailure.id}/versions`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Idempotency-Key": `duplicate-${suffix}`
      },
      body: uploadForm("员工手册-v2.md")
    }
  );
  if (duplicate.status !== 409) throw new Error("相同当前内容未返回 409");

  const currentOriginal = await fetch(
    `${api}/api/v1/documents/${afterFailure.id}/original`,
    {
      headers: { Authorization: `Bearer ${token}` }
    }
  );
  const currentText = await currentOriginal.text();
  if (!currentText.includes("二十天")) throw new Error("当前原件不是新版本");
  const historicalOriginal = await fetch(
    `${api}/api/v1/documents/${afterFailure.id}/original?version=1`,
    { headers: { Authorization: `Bearer ${token}` } }
  );
  const historicalText = await historicalOriginal.text();
  if (!historicalText.includes("十五天") || historicalText.includes("二十天")) {
    throw new Error("历史原件内容不正确");
  }

  await page.goto(`${web}/#/chat/workbench`);
  await page
    .locator(".pdl-conversation-item")
    .filter({ hasText: `版本验收${suffix}` })
    .click();
  await page.getByRole("button", { name: "[1] 查看来源" }).click();
  await page.getByText("引用版本：1", { exact: true }).waitFor();
  await page.getByRole("button", { name: "查看原文", exact: true }).click();
  const historicalDialog = page.getByRole("dialog", { name: "员工手册-v1.md" });
  await historicalDialog
    .getByText("正式员工每年带薪年假十五天", { exact: false })
    .waitFor();
  await historicalDialog
    .locator(".el-dialog__footer")
    .getByRole("button", { name: "关闭" })
    .click();

  await page
    .locator(".pdl-chat-sidebar-header")
    .getByRole("button", { name: "新会话", exact: true })
    .click();
  await page.getByPlaceholder("输入你的问题").fill(newQuestion);
  await page.getByRole("button", { name: "发送", exact: true }).click();
  await page
    .getByText("二十天", { exact: false })
    .first()
    .waitFor({ timeout: 60000 });
  await page.getByRole("button", { name: "[1] 查看来源" }).waitFor();
  await page.getByRole("button", { name: "[1] 查看来源" }).click();
  await page
    .getByText(`引用版本：${versionResult.version}`, { exact: true })
    .waitFor();

  const assets = path.join(root, "docs/acceptance/assets");
  fs.mkdirSync(assets, { recursive: true });
  await page.screenshot({
    path: path.join(assets, "PRODUCT-document-version.png"),
    fullPage: true
  });
  if (errors.length) throw new Error(errors.join(" | "));
  const evidence = {
    passed: true,
    failed_version_keeps_current: 1,
    current_version: versionResult.version,
    historical_citation_version: 1,
    current_citation_version: versionResult.version,
    historical_original_preserved: true,
    idempotent_repeat: true,
    duplicate_content_status: duplicate.status,
    real_new_answer: true
  };
  fs.writeFileSync(
    path.join(root, "docs/acceptance/PRODUCT-document-version.json"),
    JSON.stringify(evidence, null, 2)
  );
  console.log(
    "PASS document version upload, failure retention and historical citation",
    evidence
  );
} catch (error) {
  if (kbID) {
    const diagnostic = await documents().catch(() => null);
    console.error("VERSION_DOCUMENT_DIAGNOSTIC", diagnostic);
  }
  if (browser) {
    const pages = browser.contexts().flatMap(context => context.pages());
    if (pages[0])
      await pages[0].screenshot({
        path: "/tmp/pdl-version-failure.png",
        fullPage: true
      });
  }
  console.error("VERSION_BROWSER_ERRORS", errors);
  throw error;
} finally {
  if (browser) await browser.close();
  if (kbID)
    await request(`/api/v1/knowledge-bases/${kbID}`, {
      method: "DELETE"
    }).catch(() => {});
}

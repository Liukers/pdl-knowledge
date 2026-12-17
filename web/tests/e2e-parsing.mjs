import { chromium } from "playwright";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const root = process.env.ROOT_DIR;
const tmp = process.env.TMP_DIR;
const fixtures = process.env.PARSING_FIXTURE_DIR;
const api = "http://127.0.0.1:18080";
const web = "http://127.0.0.1:8848";
const suffix = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
const kbName = `解析预览-${suffix}`;
const mimeTypes = {
  ".md": "text/markdown",
  ".txt": "text/plain",
  ".docx":
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  ".pdf": "application/pdf"
};
let browser;
let kbID = "";
let otherUserID = 0;
const browserErrors = [];

async function login(username, password) {
  const captcha = await (await fetch(`${api}/api/v1/system/captcha`)).json();
  const result = await (
    await fetch(`${api}/api/v1/system/login`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username,
        password,
        captchaId: captcha.data.captchaId,
        captchaCode: "0000"
      })
    })
  ).json();
  if (result.code !== 200) throw new Error(result.message || "登录失败");
  return result.data.token;
}
const token = await login("admin", "admin123");
async function request(route, options = {}, authToken = token) {
  const requestHeaders = {
    Authorization: `Bearer ${authToken}`,
    "Content-Type": "application/json",
    ...(options.headers || {})
  };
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
      type: mimeTypes[path.extname(filename)]
    }),
    filename
  );
  return form;
}
async function upload(filename, documentID = "", keySuffix = "") {
  const route = documentID
    ? `/api/v1/documents/${documentID}/versions`
    : `/api/v1/knowledge-bases/${kbID}/documents`;
  return request(route, {
    method: "POST",
    headers: {
      "Idempotency-Key": `parsing-${keySuffix || filename}-${suffix}`
    },
    body: uploadForm(filename)
  });
}
async function documents() {
  return (await request(`/api/v1/knowledge-bases/${kbID}/documents`)).items;
}
async function documentByID(documentID) {
  return (await documents()).find(item => item.id === documentID);
}
async function waitCurrent(documentID, version) {
  for (let attempt = 0; attempt < 180; attempt++) {
    const document = await documentByID(documentID);
    if (document?.current_version === version && document.status === "ready")
      return document;
    if (
      document?.latest_version === version &&
      document.latest_status === "failed"
    )
      throw new Error(document.failure_reason || `版本 ${version} 处理失败`);
    await new Promise(resolve => setTimeout(resolve, 500));
  }
  throw new Error(`文档版本 ${version} 未及时就绪`);
}
async function waitLatestFailure(documentID, version) {
  for (let attempt = 0; attempt < 180; attempt++) {
    const document = await documentByID(documentID);
    if (
      document?.latest_version === version &&
      document.latest_status === "failed"
    )
      return document;
    await new Promise(resolve => setTimeout(resolve, 500));
  }
  throw new Error(`失败版本 ${version} 未进入终态`);
}
async function parsing(documentID, version, authToken = token) {
  const query = version ? `?version=${version}` : "";
  return request(
    `/api/v1/documents/${documentID}/parsing${query}`,
    {},
    authToken
  );
}
async function selectVersion(page, version) {
  const responsePromise = page.waitForResponse(
    response =>
      response.url().includes(`/parsing?version=${version}`) &&
      response.request().method() === "GET"
  );
  await page.locator(".parsing-toolbar .el-select").click();
  await page
    .getByRole("option", { name: new RegExp(`版本 ${version} ·`) })
    .click();
  const response = await responsePromise;
  if (!response.ok()) throw new Error(`浏览器切换版本 ${version} 失败`);
}

try {
  const kb = await request("/api/v1/knowledge-bases", {
    method: "POST",
    body: JSON.stringify({
      name: kbName,
      description: "四类文档解析、版本隔离和权限验收"
    })
  });
  kbID = kb.id;
  const mdUpload = await upload("员工手册-v1.md", "", "md-v1");
  const mdID = mdUpload.document_id;
  await waitCurrent(mdID, 1);

  const conversation = await request("/api/v1/conversations", {
    method: "POST",
    body: JSON.stringify({ title: `解析历史来源-${suffix}` })
  });
  const chatResponse = await fetch(`${api}/api/v1/chat/completions`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json"
    },
    body: JSON.stringify({
      conversation_id: conversation.id,
      question: "正式员工年假多少天？请引用资料。",
      kb_ids: [kbID]
    })
  });
  const sse = await chatResponse.text();
  if (
    !chatResponse.ok ||
    !sse.includes("event: citations") ||
    !/"outcome"\s*:\s*"answered"/.test(sse)
  ) {
    throw new Error("真实 Chat 未形成用于保留历史版本的引用");
  }

  await upload("扫描件.pdf", mdID, "failed-v2");
  const afterFailure = await waitLatestFailure(mdID, 2);
  if (afterFailure.current_version !== 1 || afterFailure.status !== "ready")
    throw new Error("失败新版本影响当前可用版本");
  const defaultAfterFailure = await parsing(mdID);
  const failedVersion = await parsing(mdID, 2);
  if (
    defaultAfterFailure.version !== 1 ||
    defaultAfterFailure.status !== "ready" ||
    defaultAfterFailure.failure_reason !== null ||
    !defaultAfterFailure.parsed_text.includes("十五天")
  ) {
    throw new Error("存在失败原因时当前 ready 版本被误隐藏");
  }
  if (
    failedVersion.status !== "failed" ||
    !failedVersion.failure_reason?.includes("扫描件或无文本 PDF") ||
    failedVersion.parsed_text !== null ||
    failedVersion.chunks.length !== 0
  ) {
    throw new Error("失败版本原因或空结果不正确");
  }

  browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
  const page = await browser.newPage({
    viewport: { width: 1440, height: 1000 }
  });
  await page.emulateMedia({ reducedMotion: "reduce" });
  page.on("pageerror", error => browserErrors.push(error.message));
  page.on("console", message => {
    if (message.type() === "error") browserErrors.push(message.text());
  });
  await page.goto(`${web}/#/login`);
  await page.getByPlaceholder("请输入账号").fill("admin");
  await page.getByPlaceholder("请输入密码").fill("admin123");
  await page.getByPlaceholder("请输入验证码").fill("0000");
  await page.getByRole("button", { name: "登录", exact: true }).click();
  await page.waitForURL(/welcome/, { timeout: 30000 });
  await page.goto(`${web}/#/knowledge/detail/${kbID}`);
  let row = page.getByRole("row", { name: /员工手册-v1\.md/ });
  await row.getByRole("button", { name: "解析预览" }).click();
  let dialog = page.getByRole("dialog", { name: /解析预览/ });
  await dialog.locator("[data-testid='parsed-text']").waitFor();
  if (!(await dialog.textContent()).includes("十五天"))
    throw new Error("浏览器未展示失败后的旧版本解析文本");
  await selectVersion(page, 2);
  await dialog
    .getByText("扫描件或无文本 PDF 不支持", { exact: false })
    .waitFor();
  await dialog
    .getByText("此版本没有可预览的解析文本", { exact: true })
    .waitFor();
  await dialog.getByRole("button", { name: "关闭", exact: true }).click();

  await upload("员工手册-v3.md", mdID, "ready-v3");
  await waitCurrent(mdID, 3);
  const current = await parsing(mdID);
  const historical = await parsing(mdID, 1);
  if (
    current.version !== 3 ||
    !current.parsed_text.includes("二十天") ||
    current.parsed_text.includes("十五天") ||
    historical.version !== 1 ||
    !historical.parsed_text.includes("十五天") ||
    historical.parsed_text.includes("二十天")
  ) {
    throw new Error("历史版本与当前版本解析文本串数据");
  }

  const uploaded = {
    md_v1: { documentID: mdID, version: 1, filename: "员工手册-v1.md" },
    md_v3: { documentID: mdID, version: 3, filename: "员工手册-v3.md" }
  };
  for (const [key, filename] of [
    ["txt", "项目说明.txt"],
    ["docx", "产品手册.docx"],
    ["pdf", "文本手册.pdf"]
  ]) {
    const result = await upload(filename, "", key);
    uploaded[key] = { documentID: result.document_id, version: 1, filename };
    await waitCurrent(result.document_id, 1);
  }
  const previews = [];
  for (const [key, item] of Object.entries(uploaded)) {
    const response = await parsing(item.documentID, item.version);
    previews.push({
      key,
      filename: item.filename,
      fixture: path.join(fixtures, item.filename),
      document_id: item.documentID,
      response
    });
  }

  const unauthenticated = await fetch(
    `${api}/api/v1/documents/${mdID}/parsing`
  );
  const roles = await request("/api/v1/system/roles/options");
  const normalRole = roles.data.find(
    item => item.roleCode === "user" || item.roleName === "普通用户"
  );
  const username = `p07_${suffix.replaceAll("-", "_")}`;
  const password = "Parsing-Test-123";
  const created = await request("/api/v1/system/users", {
    method: "POST",
    body: JSON.stringify({
      username,
      password,
      roleId: normalRole.id,
      status: 1
    })
  });
  otherUserID = created.data;
  const otherToken = await login(username, password);
  const nonMemberResponse = await fetch(
    `${api}/api/v1/documents/${mdID}/parsing`,
    { headers: { Authorization: `Bearer ${otherToken}` } }
  );
  const nonMemberBody = await nonMemberResponse.text();
  await request(`/api/v1/knowledge-bases/${kbID}/members`, {
    method: "PUT",
    body: JSON.stringify({
      members: [{ user_id: otherUserID, role: "reader" }]
    })
  });
  const readerPreview = await parsing(mdID, 3, otherToken);
  await request(`/api/v1/knowledge-bases/${kbID}/members`, {
    method: "PUT",
    body: JSON.stringify({ members: [] })
  });
  const revokedResponse = await fetch(
    `${api}/api/v1/documents/${mdID}/parsing`,
    { headers: { Authorization: `Bearer ${otherToken}` } }
  );
  const revokedBody = await revokedResponse.text();
  if (
    unauthenticated.status !== 401 ||
    nonMemberResponse.status !== 403 ||
    revokedResponse.status !== 403 ||
    readerPreview.version !== 3 ||
    nonMemberBody.includes("二十天") ||
    revokedBody.includes("二十天")
  ) {
    throw new Error("解析预览未认证、非成员或撤权访问控制失败");
  }

  const reloadedDocuments = page.waitForResponse(
    response =>
      response.url().endsWith(`/api/v1/knowledge-bases/${kbID}/documents`) &&
      response.request().method() === "GET"
  );
  await page.reload();
  const reloadedItems = (await (await reloadedDocuments).json()).items;
  if (!reloadedItems.some(item => item.filename === "员工手册-v3.md")) {
    throw new Error("浏览器重新加载后的文档列表缺少当前 v3 文件名");
  }
  row = page.getByRole("row", { name: /员工手册-v3\.md/ });
  await row.getByRole("button", { name: "解析预览" }).click();
  dialog = page.getByRole("dialog", { name: /解析预览/ });
  await dialog.locator("[data-testid='parsed-text']").waitFor();
  const currentText = await dialog
    .locator("[data-testid='parsed-text']")
    .textContent();
  if (!currentText.includes("二十天") || currentText.includes("十五天"))
    throw new Error("浏览器当前版本解析文本错误");
  await dialog.getByRole("tab", { name: /分块结果/ }).click();
  const currentChunkCount = await dialog.locator(".parsing-chunk").count();
  if (currentChunkCount !== current.chunks.length)
    throw new Error("浏览器分块数量与接口不一致");
  await dialog
    .locator(".parsing-chunk-content")
    .filter({ hasText: "二十天" })
    .waitFor();
  await selectVersion(page, 1);
  await dialog.getByRole("tab", { name: /解析纯文本/ }).click();
  const historicalText = await dialog
    .locator("[data-testid='parsed-text']")
    .textContent();
  if (!historicalText.includes("十五天") || historicalText.includes("二十天"))
    throw new Error("浏览器历史版本切换串数据");
  await selectVersion(page, 3);
  await dialog.getByRole("tab", { name: /分块结果/ }).click();
  await dialog
    .locator(".parsing-chunk-content")
    .filter({ hasText: "二十天" })
    .waitFor();
  const assets = path.join(root, "docs/acceptance/assets");
  fs.mkdirSync(assets, { recursive: true });
  await page.screenshot({
    path: path.join(assets, "PRODUCT-parsing-preview.png"),
    fullPage: true
  });
  if (browserErrors.length) throw new Error(browserErrors.join(" | "));

  const state = {
    previews,
    failed_version: failedVersion,
    default_after_failure: defaultAfterFailure,
    permission_statuses: {
      unauthenticated: unauthenticated.status,
      non_member: nonMemberResponse.status,
      reader: 200,
      revoked: revokedResponse.status
    }
  };
  const statePath = path.join(tmp, "product-07-state.json");
  fs.writeFileSync(statePath, JSON.stringify(state));
  execFileSync(
    path.join(root, "ai/.venv/bin/python"),
    [path.join(root, "tests/acceptance/product_07_verify.py"), statePath],
    { cwd: path.join(root, "ai"), stdio: "inherit" }
  );
  const verification = JSON.parse(
    fs.readFileSync(path.join(tmp, "product-07-verification.json"), "utf8")
  );
  const evidence = {
    passed: true,
    ...verification,
    real_chat_citation: true,
    current_version_after_failure: defaultAfterFailure.version,
    failed_version_reason: true,
    historical_version_isolated: true,
    browser_chunk_count: currentChunkCount,
    browser_errors: browserErrors.length,
    ...state.permission_statuses
  };
  fs.writeFileSync(
    path.join(root, "docs/acceptance/PRODUCT-parsing-preview.json"),
    JSON.stringify(evidence, null, 2)
  );
  console.log(
    "PASS real four-format parsing, version isolation, permissions and Chromium preview",
    evidence
  );
} catch (error) {
  if (browser) {
    const pages = browser.contexts().flatMap(context => context.pages());
    if (pages[0]) {
      await pages[0].screenshot({
        path: "/tmp/pdl-parsing-failure.png",
        fullPage: true
      });
      fs.writeFileSync(
        "/tmp/pdl-parsing-failure.txt",
        await pages[0].locator("body").textContent()
      );
    }
  }
  console.error("PARSING_BROWSER_ERRORS", browserErrors);
  throw error;
} finally {
  if (browser) await browser.close();
  if (otherUserID)
    await request(`/api/v1/system/users/${otherUserID}`, {
      method: "DELETE"
    }).catch(() => {});
  if (kbID)
    await request(`/api/v1/knowledge-bases/${kbID}`, {
      method: "DELETE"
    }).catch(() => {});
}

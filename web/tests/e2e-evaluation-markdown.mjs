import { chromium } from "playwright";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { isDeepStrictEqual } from "node:util";

const root = process.env.ROOT_DIR;
const tmp = process.env.TMP_DIR;
const api = "http://127.0.0.1:18080";
const web = "http://127.0.0.1:8848";
const suffix = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
let browser;
let kbID = "";
let userID = 0;
let runID = "";
let datasetID = "";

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
  const headers = {
    Authorization: `Bearer ${authToken}`,
    "Content-Type": "application/json",
    ...(options.headers || {})
  };
  if (options.body instanceof FormData) delete headers["Content-Type"];
  const response = await fetch(`${api}${route}`, { ...options, headers });
  const body = await response.json();
  if (typeof body.code === "number" && body.code !== 200)
    throw new Error(`业务请求被拒绝: ${body.code}`);
  if (!response.ok)
    throw new Error(`${response.status} ${body.message || route}`);
  return body;
}

try {
  const kb = await request("/api/v1/knowledge-bases", {
    method: "POST",
    body: JSON.stringify({
      name: `Markdown报告-${suffix}`,
      description: "完整真实评测报告导出验收"
    })
  });
  kbID = kb.id;
  const form = new FormData();
  form.append(
    "file",
    new Blob(
      [fs.readFileSync(path.join(root, "tests/fixtures/golden-source.md"))],
      {
        type: "text/markdown"
      }
    ),
    "golden-source.md"
  );
  const uploaded = await request(`/api/v1/knowledge-bases/${kbID}/documents`, {
    method: "POST",
    headers: { "Idempotency-Key": `report-${suffix}` },
    body: form
  });
  const documentID = uploaded.document_id;
  for (let attempt = 0; attempt < 120; attempt++) {
    const documents = await request(
      `/api/v1/knowledge-bases/${kbID}/documents`
    );
    const document = documents.items.find(item => item.id === documentID);
    if (document?.status === "ready") break;
    if (document?.status === "failed") throw new Error(document.failure_reason);
    if (attempt === 119) throw new Error("金标准文档未及时就绪");
    await new Promise(resolve => setTimeout(resolve, 500));
  }
  const dataset = await request("/api/v1/evaluation-datasets", {
    method: "POST",
    body: JSON.stringify({
      kb_id: kbID,
      document_id: documentID,
      version: `report-${suffix}`,
      cases: JSON.parse(
        fs.readFileSync(path.join(root, "tests/golden/questions.json"), "utf8")
      )
    })
  });
  const created = await request("/api/v1/evaluations", {
    method: "POST",
    body: JSON.stringify({ dataset_id: dataset.id })
  });
  runID = created.id;
  datasetID = dataset.id;
  let listed;
  for (let attempt = 0; attempt < 240; attempt++) {
    listed = await request("/api/v1/evaluations");
    const current = listed.items.find(item => item.id === runID);
    if (current?.status === "done") break;
    if (current?.status === "failed") throw new Error("真实评测运行失败");
    if (attempt === 239) throw new Error("真实评测未及时完成");
    await new Promise(resolve => setTimeout(resolve, 1000));
  }
  const detail = await request(`/api/v1/evaluations/${runID}`);
  if (
    detail.results.length !== 30 ||
    detail.results.some(item => item.status !== "done")
  )
    throw new Error("完整评测不是 30 条全部完成");

  const roles = await request("/api/v1/system/roles/options");
  const normalRole = roles.data.find(
    item => item.roleCode === "user" || item.roleName === "普通用户"
  );
  const username = `p09_${suffix.replaceAll("-", "_")}`;
  const password = "Report-Test-123";
  const user = await request("/api/v1/system/users", {
    method: "POST",
    body: JSON.stringify({
      username,
      password,
      roleId: normalRole.id,
      status: 1
    })
  });
  userID = user.data;
  const otherToken = await login(username, password);
  const forbidden = await fetch(
    `${api}/api/v1/evaluations/${runID}/export/markdown`,
    { headers: { Authorization: `Bearer ${otherToken}` } }
  );
  const unauthenticated = await fetch(
    `${api}/api/v1/evaluations/${runID}/export/markdown`
  );
  if (forbidden.status !== 403 || unauthenticated.status !== 401)
    throw new Error("Markdown 导出权限矩阵不符合要求");

  const markdownResponse = await fetch(
    `${api}/api/v1/evaluations/${runID}/export/markdown`,
    { headers: { Authorization: `Bearer ${token}` } }
  );
  const markdown = await markdownResponse.text();
  if (
    !markdownResponse.ok ||
    !markdownResponse.headers.get("content-type")?.includes("text/markdown") ||
    markdownResponse.headers.get("cache-control") !== "private, no-store" ||
    markdownResponse.headers.get("x-content-type-options") !== "nosniff" ||
    markdownResponse.headers.get("content-disposition")?.includes(runID)
  ) {
    throw new Error("Markdown 响应类型、安全头或文件名不符合要求");
  }
  const reportPath = path.join(
    root,
    "docs/acceptance/PRODUCT-evaluation-report.md"
  );
  fs.writeFileSync(reportPath, markdown);
  const jsonResponse = await fetch(
    `${api}/api/v1/evaluations/${runID}/export`,
    {
      headers: { Authorization: `Bearer ${token}` }
    }
  );
  const jsonExport = await jsonResponse.json();
  if (!jsonResponse.ok || !isDeepStrictEqual(jsonExport, detail))
    throw new Error("既有 JSON 导出与运行详情不一致");

  const statePath = path.join(tmp, "product-09-state.json");
  fs.writeFileSync(
    statePath,
    JSON.stringify({
      detail,
      report_path: reportPath,
      golden_path: path.join(root, "tests/golden/questions.json")
    }),
    { mode: 0o600 }
  );
  execFileSync(
    path.join(root, "ai/.venv/bin/python"),
    [path.join(root, "tests/acceptance/product_09_verify.py"), statePath],
    { cwd: path.join(root, "ai"), stdio: "inherit" }
  );

  browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
  const page = await browser.newPage({
    viewport: { width: 1440, height: 1000 }
  });
  const browserErrors = [];
  page.on("pageerror", error => browserErrors.push(error.message));
  page.on("console", message => {
    if (message.type() === "error") browserErrors.push(message.text());
  });
  await page.goto(`${web}/#/login`);
  await page.getByPlaceholder("请输入账号").fill("admin");
  await page.getByPlaceholder("请输入密码").fill("admin123");
  await page.getByPlaceholder("请输入验证码").fill("0000");
  await page.getByRole("button", { name: "登录", exact: true }).click();
  await page.waitForURL(/welcome/);
  await page.goto(`${web}/#/evaluation`);
  const runIndex = listed.items.findIndex(item => item.id === runID);
  const row = page.locator(".el-table__body tbody tr").nth(runIndex);
  await row.getByText("已完成", { exact: true }).waitFor();
  const downloadPromise = page.waitForEvent("download");
  await row.getByRole("button", { name: "导出 Markdown", exact: true }).click();
  const download = await downloadPromise;
  if (download.suggestedFilename() !== "evaluation-report.md")
    throw new Error("Markdown 下载文件名包含内部信息或名称错误");
  const downloaded = path.join(tmp, "browser-evaluation-report.md");
  await download.saveAs(downloaded);
  if (fs.readFileSync(downloaded, "utf8") !== markdown)
    throw new Error("浏览器下载内容与直接 Markdown 导出不同");
  const jsonDownloadPromise = page.waitForEvent("download");
  await row.getByRole("button", { name: "导出 JSON", exact: true }).click();
  const jsonDownload = await jsonDownloadPromise;
  const browserJSON = path.join(tmp, "browser-evaluation.json");
  await jsonDownload.saveAs(browserJSON);
  if (
    !isDeepStrictEqual(JSON.parse(fs.readFileSync(browserJSON, "utf8")), detail)
  )
    throw new Error("浏览器 JSON 导出回归失败");
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth + 1
  );
  if (overflow || browserErrors.length)
    throw new Error(`页面异常: ${browserErrors.join(" | ")}`);
  const assets = path.join(root, "docs/acceptance/assets");
  fs.mkdirSync(assets, { recursive: true });
  await page.screenshot({
    path: path.join(assets, "PRODUCT-evaluation-markdown.png"),
    fullPage: true
  });

  const verification = JSON.parse(
    fs.readFileSync(path.join(tmp, "product-09-verification.json"), "utf8")
  );
  const evidence = {
    passed: true,
    ...verification,
    non_admin: forbidden.status,
    unauthenticated: unauthenticated.status,
    json_export_matches_detail: true,
    browser_markdown_matches_api: true,
    browser_json_matches_detail: true,
    browser_errors: browserErrors.length,
    horizontal_overflow: overflow
  };
  fs.writeFileSync(
    path.join(root, "docs/acceptance/PRODUCT-evaluation-markdown.json"),
    JSON.stringify(evidence, null, 2)
  );
  console.log(
    "PASS full real evaluation Markdown/JSON export and Chromium downloads",
    {
      cases: verification.case_count,
      non_admin: forbidden.status,
      unauthenticated: unauthenticated.status
    }
  );
} finally {
  if (browser) await browser.close();
  try {
    if (runID || datasetID) {
      execFileSync(
        path.join(root, "ai/.venv/bin/python"),
        [path.join(root, "tests/acceptance/product_09_cleanup.py")],
        {
          cwd: path.join(root, "ai"),
          env: {
            ...process.env,
            PRODUCT09_RUN_ID: runID,
            PRODUCT09_DATASET_ID: datasetID
          },
          stdio: "inherit"
        }
      );
    }
  } finally {
    if (userID)
      await request(`/api/v1/system/users/${userID}`, { method: "DELETE" });
    if (kbID)
      await request(`/api/v1/knowledge-bases/${kbID}`, { method: "DELETE" });
  }
}

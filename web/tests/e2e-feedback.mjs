import { chromium } from "playwright";
import { createHash } from "node:crypto";
import fs from "node:fs";
import path from "node:path";

const root = process.env.ROOT_DIR;
const api = "http://127.0.0.1:18080";
const web = process.env.UI_BASE_URL || "http://127.0.0.1:8848";
const suffix = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
const kbName = `反馈闭环-${suffix}`;
const sourceText = "正式员工每年带薪年假十五天。";
const question = `正式员工年假多少天？请引用资料。（验收 ${suffix}）`;
const baseVersion = `base-${suffix}`;
const goldenVersion = `golden-${suffix}`;
let browser;
const errors = [];
let crossKBStatus = null;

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
const headers = { Authorization: `Bearer ${token}`, "Content-Type": "application/json" };
async function request(route, options = {}) {
  const requestHeaders = { ...headers, ...(options.headers || {}) };
  if (options.body instanceof FormData) delete requestHeaders["Content-Type"];
  const response = await fetch(`${api}${route}`, {
    ...options,
    headers: requestHeaders
  });
  const body = await response.json();
  if (!response.ok) throw new Error(`${response.status} ${body.message || route}`);
  return body;
}

const createdKB = await request("/api/v1/knowledge-bases", {
  method: "POST",
  body: JSON.stringify({ name: kbName, description: "反馈闭环真实验收" })
});
const form = new FormData();
form.append(
  "file",
  new Blob([`# 员工手册\n\n## 休假\n\n${sourceText}`], { type: "text/markdown" }),
  "员工手册.md"
);
await request(`/api/v1/knowledge-bases/${createdKB.id}/documents`, {
  method: "POST",
  headers: { Authorization: `Bearer ${token}`, "Idempotency-Key": `feedback-${suffix}` },
  body: form
});
let documents;
for (let attempt = 0; attempt < 90; attempt++) {
  documents = await request(`/api/v1/knowledge-bases/${createdKB.id}/documents`);
  if (documents.items[0]?.status === "ready") break;
  if (documents.items[0]?.status === "failed") {
    throw new Error(documents.items[0].failure_reason || "文档索引失败");
  }
  await new Promise(resolve => setTimeout(resolve, 1000));
}
const document = documents?.items[0];
if (!document || document.status !== "ready") throw new Error("文档未及时就绪");

const baseDataset = await request("/api/v1/evaluation-datasets", {
  method: "POST",
  body: JSON.stringify({
    kb_id: createdKB.id,
    document_id: document.id,
    version: baseVersion,
    cases: [
      {
        id: "base-001",
        question: "正式员工年假多少天？",
        answerable: true,
        source_text: sourceText,
        document: "员工手册.md",
        heading_path: ["员工手册", "休假"],
        content_hash: createHash("sha256").update(sourceText).digest("hex")
      }
    ]
  })
});

try {
  browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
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
  await page.getByRole("button", { name: "无用", exact: true }).click();
  await page.getByText("反馈已保存", { exact: true }).waitFor();

  const pending = await request(
    "/api/v1/feedback?value=not_helpful&status=pending&page_size=100"
  );
  const pendingMessage = pending.items.find(item => item.question === question);
  if (!pendingMessage) throw new Error("反馈未进入待处理列表");
  const invalidSource = await fetch(
    `${api}/api/v1/feedback/${pendingMessage.message_id}/golden`,
    {
      method: "POST",
      headers,
      body: JSON.stringify({
        dataset_id: baseDataset.id,
        version: `invalid-${suffix}`,
        answerable: true,
        document_id: document.id,
        source_text: "这段原文不属于当前文档分块"
      })
    }
  );
  if (invalidSource.status !== 400) throw new Error("伪造标准原文未被拒绝");
  const datasetsBefore = await request("/api/v1/evaluation-datasets");
  const otherDataset = datasetsBefore.items.find(item => item.kb_id !== createdKB.id);
  if (otherDataset) {
    const crossKB = await fetch(
      `${api}/api/v1/feedback/${pendingMessage.message_id}/golden`,
      {
        method: "POST",
        headers,
        body: JSON.stringify({
          dataset_id: otherDataset.id,
          version: `cross-${suffix}`,
          answerable: true,
          document_id: otherDataset.document_id,
          source_text: sourceText
        })
      }
    );
    if (crossKB.status !== 403) throw new Error("跨知识库反馈关联未被拒绝");
    crossKBStatus = crossKB.status;
  }

  await page.goto(`${web}/#/evaluation`);
  await page.getByRole("tab", { name: "反馈闭环" }).click();
  const row = page.getByRole("row", { name: new RegExp(suffix) });
  await row.waitFor();
  await row.getByRole("button", { name: "处理反馈" }).click();
  const dialog = page.getByRole("dialog", { name: "无用反馈处理" });
  await dialog.waitFor();
  await dialog.getByLabel("新数据集版本").fill(goldenVersion);
  await dialog.getByRole("button", { name: "创建新数据集版本" }).click();
  await dialog.waitFor({ state: "hidden" });
  await page.getByRole("tab", { name: "评测运行", exact: true }).waitFor();
  await page.locator(".pdl-run-actions .el-select").getByText(goldenVersion).waitFor();
  await page.getByRole("button", { name: "新建评测运行" }).click();
  const runRow = page.locator(".el-table__body tr").first();
  await runRow.getByText("已完成", { exact: true }).waitFor({ timeout: 180000 });

  const linked = await request(
    `/api/v1/feedback?value=not_helpful&status=added&page_size=100`
  );
  const feedback = linked.items.find(item => item.question === question);
  if (!feedback?.case_id || feedback.dataset_version !== goldenVersion) {
    throw new Error("反馈没有正确关联新数据集");
  }
  const datasets = await request("/api/v1/evaluation-datasets");
  const golden = datasets.items.find(item => item.id === feedback.dataset_id);
  if (!golden || golden.case_count !== 2) throw new Error("新数据集没有保留原用例并追加反馈");
  const duplicate = await request(`/api/v1/feedback/${feedback.message_id}/golden`, {
    method: "POST",
    body: JSON.stringify({
      dataset_id: golden.id,
      version: `duplicate-${suffix}`,
      answerable: true,
      document_id: document.id,
      source_text: sourceText
    })
  });
  if (!duplicate.duplicate || duplicate.dataset_id !== golden.id) {
    throw new Error("重复关联没有幂等返回已有数据集");
  }
  const unauthorized = await fetch(`${api}/api/v1/feedback`, { method: "GET" });
  if (unauthorized.status !== 401) throw new Error("未认证反馈查询未被拒绝");

  const assets = path.join(root, "docs/acceptance/assets");
  fs.mkdirSync(assets, { recursive: true });
  await page.screenshot({ path: path.join(assets, "PRODUCT-feedback-closure.png"), fullPage: true });
  if (errors.length) throw new Error(errors.join(" | "));
  const evidence = {
    passed: true,
    kb_id: createdKB.id,
    document_id: document.id,
    message_id: feedback.message_id,
    base_version: baseVersion,
    golden_dataset_id: golden.id,
    golden_version: goldenVersion,
    case_id: feedback.case_id,
    case_count: golden.case_count,
    duplicate_idempotent: true,
    invalid_source_status: 400,
    cross_kb_status: crossKBStatus,
    unauthenticated_status: unauthorized.status,
    real_evaluation_status: "done"
  };
  fs.writeFileSync(
    path.join(root, "docs/acceptance/PRODUCT-feedback-closure.json"),
    JSON.stringify(evidence, null, 2)
  );
  console.log("PASS real feedback -> golden dataset -> evaluation closure", evidence);
} catch (error) {
  if (browser) {
    const pages = browser.contexts().flatMap(context => context.pages());
    if (pages[0]) {
      await pages[0].screenshot({ path: "/tmp/pdl-feedback-failure.png", fullPage: true });
    }
  }
  console.error("FEEDBACK_BROWSER_ERRORS", errors);
  throw error;
} finally {
  if (browser) await browser.close();
}

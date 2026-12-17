import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const root = process.env.ROOT_DIR;
const tmp = process.env.TMP_DIR;
const state = JSON.parse(
  fs.readFileSync(path.join(tmp, "evaluation-state.json"), "utf8")
);
let browser;
const errors = [];
try {
  browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
  const page = await browser.newPage({
    viewport: { width: 1440, height: 900 }
  });
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => {
    if (message.type() === "error") errors.push(message.text());
  });
  await page.goto("http://127.0.0.1:8848/#/login");
  await page.getByPlaceholder("账号").fill("admin");
  await page.getByPlaceholder("密码").fill("admin123");
  await page.getByPlaceholder("验证码").fill("0000");
  await page.getByRole("button", { name: "登录" }).click();
  await page.waitForURL(/welcome/);
  await page.goto("http://127.0.0.1:8848/#/evaluation");
  await page.locator(".pdl-evaluation-form .el-select").nth(0).click();
  await page.getByRole("option", { name: state.kb_name }).click();
  await page.locator(".pdl-evaluation-form .el-select").nth(1).click();
  await page.getByRole("option", { name: "golden-source.md" }).click();
  await page.getByLabel("数据集版本").fill(state.dataset_version);
  await page
    .getByLabel("金标准 JSON 文件")
    .setInputFiles(path.join(root, "tests/golden/questions.json"));
  await page.getByRole("button", { name: "导入数据集" }).click();
  await page.getByText("金标准数据集已导入").waitFor();
  const createResponsePromise = page.waitForResponse(
    response =>
      response.request().method() === "POST" &&
      new URL(response.url()).pathname === "/api/v1/evaluations"
  );
  const listResponsePromise = page.waitForResponse(
    response =>
      response.request().method() === "GET" &&
      new URL(response.url()).pathname === "/api/v1/evaluations"
  );
  await page.getByRole("button", { name: "新建评测运行" }).click();
  const createdRun = await (await createResponsePromise).json();
  const listedRuns = await (await listResponsePromise).json();
  const runIndex = listedRuns.items.findIndex(
    item => item.id === createdRun.id
  );
  if (runIndex < 0) throw new Error("新建评测运行未出现在列表中");
  const firstRun = page.locator(".el-table__body tbody tr").nth(runIndex);
  await firstRun
    .getByText("已完成", { exact: true })
    .waitFor({ timeout: 180000 });
  const detailResponsePromise = page.waitForResponse(
    response =>
      response.request().method() === "GET" &&
      new URL(response.url()).pathname ===
        `/api/v1/evaluations/${createdRun.id}`
  );
  await firstRun.getByRole("button", { name: "查看" }).click();
  const detailResponse = await (await detailResponsePromise).json();
  if (
    detailResponse.id !== createdRun.id ||
    detailResponse.results.length !== 30
  )
    throw new Error("详情响应不是本次创建的 30 条用例评测");
  const dialog = page.getByRole("dialog");
  await dialog.locator(".el-table__body tbody tr").first().waitFor();
  const resultCount = await dialog.locator(".el-table__body tbody tr").count();
  if (resultCount !== 30)
    throw new Error(`评测详情用例数 ${resultCount} != 30`);
  await dialog
    .getByRole("button", { name: "Close" })
    .click()
    .catch(async () => {
      await page.keyboard.press("Escape");
    });
  const assets = path.join(root, "docs/acceptance/assets");
  fs.mkdirSync(assets, { recursive: true });
  await page.screenshot({
    path: path.join(assets, "evaluation-report.png"),
    fullPage: true
  });
  const downloadPromise = page.waitForEvent("download");
  await firstRun
    .getByRole("button", { name: "导出 JSON", exact: true })
    .click();
  const download = await downloadPromise;
  const exported = path.join(tmp, "evaluation-export.json");
  await download.saveAs(exported);
  const report = JSON.parse(fs.readFileSync(exported, "utf8"));
  if (report.results.length !== 30 || report.status !== "done")
    throw new Error("导出报告与详情不一致");
  if (report.metrics.recall_at_5 !== 0.95 || report.metrics.prompt_tokens <= 0)
    throw new Error(`产品评测指标异常: ${JSON.stringify(report.metrics)}`);
  fs.copyFileSync(
    exported,
    path.join(root, "docs/acceptance/evaluation-report.json")
  );

  await page.getByRole("tab", { name: "审计查询" }).click();
  const auditPane = page.locator("#pane-audit");
  await auditPane
    .locator(".pdl-filter-bar input")
    .first()
    .fill(state.chat_request_id);
  await auditPane.getByRole("button", { name: "查询" }).click();
  const auditRow = auditPane.getByRole("row", {
    name: new RegExp(state.chat_request_id)
  });
  await auditRow.waitFor();
  await auditRow.getByText("chat.completion", { exact: true }).waitFor();
  await page.screenshot({
    path: path.join(assets, "evaluation-audit.png"),
    fullPage: true
  });

  await page.getByRole("tab", { name: "运行观测" }).click();
  const metricPane = page.locator("#pane-metrics");
  await metricPane
    .locator(".pdl-filter-bar input")
    .first()
    .fill(state.chat_request_id);
  await metricPane.getByRole("button", { name: "查询" }).click();
  const metricRow = metricPane.getByRole("row", {
    name: new RegExp(state.chat_request_id)
  });
  await metricRow.waitFor();
  await metricRow.getByText("有用", { exact: true }).waitFor();
  if (errors.length) throw new Error(errors.join(" | "));
  console.log(
    "PASS product dataset import, Worker run, detail/export, audit, observability and zero console errors"
  );
} finally {
  if (browser) await browser.close();
}

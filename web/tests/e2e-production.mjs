import { chromium } from "playwright";
import { expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const base = process.env.PROD_BASE_URL || "http://127.0.0.1";
const root = process.env.ROOT_DIR;
const tmp = process.env.TMP_DIR;
const name = "生产冒烟";
const sample = path.join(tmp, "production.md");
fs.writeFileSync(sample, "# 员工手册\n\n正式员工每年带薪年假十五天。");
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
  page.on("response", response => {
    if (response.status() >= 400)
      errors.push(`${response.status()} ${response.url()}`);
  });
  await page.goto(base + "/#/login");
  await page.getByPlaceholder("账号").fill("admin");
  await page.getByPlaceholder("密码").fill("admin123");
  await page.getByPlaceholder("验证码").fill("0000");
  await page.getByRole("button", { name: "登录" }).click();
  await page.waitForURL(/welcome/, { timeout: 30000 });
  await page.goto(base + "/#/knowledge/list");
  await page.getByRole("button", { name: "新建知识库" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.locator("input").fill(name);
  await dialog.getByRole("button", { name: "保存" }).click();
  const row = page.getByRole("row", { name: new RegExp(name) });
  await row.getByRole("button", { name: "进入" }).click();
  await page.getByLabel("选择文档").setInputFiles(sample);
  await page.getByRole("button", { name: "上传", exact: true }).click();
  await page.getByText("上传成功").first().waitFor();
  await page.getByText("可用", { exact: true }).waitFor({ timeout: 120000 });
  await page.goto(base + "/#/chat/workbench");
  await page.locator(".pdl-chat-header .el-select").click();
  await page.getByRole("option", { name }).click();
  const composer = page.getByPlaceholder("输入你的问题");
  const question = "正式员工年假多少天？请引用资料。";
  await composer.fill(question);
  await expect(composer).toHaveValue(question);
  await expect(page.getByRole("button", { name: "发送" })).toBeEnabled({
    timeout: 5000
  });
  await page.getByRole("button", { name: "发送" }).click();
  await page
    .getByRole("button", { name: "[1] 查看来源" })
    .waitFor({ timeout: 60000 });
  await page.getByRole("button", { name: "[1] 查看来源" }).click();
  await page
    .locator(".pdl-citation-document")
    .getByText("正式员工每年带薪年假十五天。")
    .waitFor();
  const assets = path.join(root, "docs/acceptance/assets");
  fs.mkdirSync(assets, { recursive: true });
  await page.screenshot({
    path: path.join(assets, "production-smoke.png"),
    fullPage: true
  });
  await page.setViewportSize({ width: 375, height: 812 });
  await page.waitForTimeout(400);
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth
  );
  if (overflow) throw new Error("生产移动视口横向溢出");
  if (errors.length) throw new Error(errors.join(" | "));
  fs.writeFileSync(
    path.join(tmp, "production-browser.json"),
    JSON.stringify({ kbName: name, passed: true })
  );
  console.log(
    "PASS production browser login, upload/index, streaming chat, citation and mobile viewport"
  );
} catch (error) {
  if (browser) {
    const pages = browser.contexts().flatMap(context => context.pages());
    if (pages[0]) {
      console.error("PRODUCTION_BROWSER_ERRORS", errors);
      console.error(
        "PRODUCTION_BODY",
        (await pages[0].locator("body").innerText()).slice(0, 2000)
      );
      await pages[0].screenshot({
        path: path.join(root, "docs/acceptance/assets/production-error.png"),
        fullPage: true
      });
    }
  }
  throw error;
} finally {
  if (browser) await browser.close();
  fs.rmSync(sample, { force: true });
}

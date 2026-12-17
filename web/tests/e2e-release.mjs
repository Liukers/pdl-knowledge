import { chromium } from "playwright";
import { expect } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const root = process.env.ROOT_DIR;
const base = process.env.PROD_BASE_URL || "http://127.0.0.1:18084";
const assets = path.join(root, "docs/acceptance/assets");
const name = `发布冒烟-${process.env.RELEASE_SUFFIX || "local"}`;
const sample = path.join(root, "tests/fixtures/golden-source.md");
const chatEndpoint = "/api/v1/chat/completions";
const errors = [];
const expectedNetworkFailures = [];
const expectedConsoleErrors = [];
const evidence = {
  passed: false,
  candidate: "recall-v1",
  smoke: { login: false, upload: false, chat: false, citation: false },
  viewports: [],
  keyboard: false,
  network_failure: false,
  network_recovery: false,
  console_errors: errors,
  expected_network_console_errors: 0,
  screenshots: []
};
let browser;
let page;
let inducingNetworkFailure = false;

fs.mkdirSync(assets, { recursive: true });

async function pressEnter(locator) {
  await locator.focus();
  await expect(locator).toBeFocused();
  await page.keyboard.press("Enter");
}

async function assertNoOverflow(width) {
  const dimensions = await page.evaluate(() => ({
    viewport: window.innerWidth,
    content: document.documentElement.scrollWidth
  }));
  if (dimensions.content > dimensions.viewport) {
    throw new Error(`视口 ${width} 横向溢出：${JSON.stringify(dimensions)}`);
  }
}

async function screenshot(filename) {
  const target = path.join(assets, filename);
  await page.screenshot({
    path: target,
    fullPage: true,
    animations: "disabled"
  });
  evidence.screenshots.push(`docs/acceptance/assets/${filename}`);
}

try {
  const launchOptions = { headless: true, args: ["--no-sandbox"] };
  if (process.env.CHROMIUM_EXECUTABLE_PATH) {
    launchOptions.executablePath = process.env.CHROMIUM_EXECUTABLE_PATH;
  }
  browser = await chromium.launch(launchOptions);
  page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  await page.emulateMedia({ reducedMotion: "reduce" });
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => {
    if (message.type() !== "error") return;
    if (
      inducingNetworkFailure &&
      /ERR_FAILED|Failed to load resource/.test(message.text())
    ) {
      expectedConsoleErrors.push(message.text());
    } else {
      errors.push(message.text());
    }
  });
  page.on("response", response => {
    if (response.status() >= 400) {
      errors.push(`${response.status()} ${response.url()}`);
    }
  });
  page.on("requestfailed", request => {
    if (
      inducingNetworkFailure &&
      request.url().includes(chatEndpoint) &&
      request.failure()?.errorText === "net::ERR_FAILED"
    ) {
      expectedNetworkFailures.push(request.failure().errorText);
    } else {
      errors.push(
        `${request.failure()?.errorText || "REQUEST_FAILED"} ${request.url()}`
      );
    }
  });

  await page.goto(`${base}/#/login`);
  await page.getByPlaceholder("请输入账号", { exact: true }).fill("admin");
  await page.getByPlaceholder("请输入密码", { exact: true }).fill("admin123");
  await page.getByPlaceholder("请输入验证码", { exact: true }).fill("0000");
  await pressEnter(page.getByRole("button", { name: "登录", exact: true }));
  await page.waitForURL(/welcome/, { timeout: 30000 });
  evidence.smoke.login = true;

  await page.goto(`${base}/#/knowledge/list`);
  await page.getByRole("button", { name: "新建知识库" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.locator("input").fill(name);
  await dialog.locator("input").press("Enter");
  await dialog.waitFor({ state: "hidden" });
  const row = page.getByRole("row", { name: new RegExp(name) });
  await row.waitFor();
  await row.getByRole("button", { name: "进入" }).click();
  await page.getByLabel("选择文档").setInputFiles(sample);
  await pressEnter(page.getByRole("button", { name: "上传", exact: true }));
  await page.getByText("上传成功").first().waitFor();
  await page.getByText("可用", { exact: true }).waitFor({ timeout: 120000 });
  evidence.smoke.upload = true;

  await page.goto(`${base}/#/chat/workbench`);
  await page.locator(".pdl-chat-header .el-select").click();
  await page.getByRole("option", { name, exact: true }).click();
  const composer = page.getByPlaceholder("输入你的问题");
  await composer.fill("正式员工年假多少天？请引用资料。");
  await composer.focus();
  await page.keyboard.press("Control+Enter");
  const sources = page.locator(".pdl-sources");
  await sources
    .getByRole("button", { name: "[1] 查看来源" })
    .waitFor({ timeout: 60000 });
  await expect(page.locator(".pdl-assistant-content").last()).toContainText(
    "年假"
  );
  evidence.smoke.chat = true;
  evidence.keyboard = true;

  for (const viewport of [
    { width: 1440, height: 900 },
    { width: 1024, height: 768 },
    { width: 768, height: 1024 },
    { width: 375, height: 812 }
  ]) {
    await page.setViewportSize(viewport);
    await page.waitForTimeout(300);
    await assertNoOverflow(viewport.width);
    await expect(page.locator(".pdl-assistant-content").last()).toBeVisible();
    if (viewport.width === 375) await screenshot("chat-mobile.png");

    const sourceButton = sources.getByRole("button", {
      name: "[1] 查看来源"
    });
    await pressEnter(sourceButton);
    const citationContainer =
      viewport.width === 1440
        ? page.locator(".pdl-citation-panel")
        : page.locator(".pdl-citation-drawer");
    await citationContainer.waitFor();
    const citationText = citationContainer.locator(".pdl-citation-text");
    await expect(citationText).toContainText("正式员工每年带薪年假十五天");
    const style = await citationText.evaluate(element => {
      const computed = getComputedStyle(element);
      return {
        fontSize: parseFloat(computed.fontSize),
        lineHeight: parseFloat(computed.lineHeight)
      };
    });
    const citationBox = await citationText.boundingBox();
    if (
      !citationBox ||
      citationBox.x < 0 ||
      citationBox.x + citationBox.width > viewport.width + 1 ||
      style.fontSize < 14 ||
      style.lineHeight < 20
    ) {
      throw new Error(
        `视口 ${viewport.width} 引用不可读：${JSON.stringify({ citationBox, style })}`
      );
    }
    await assertNoOverflow(viewport.width);
    await screenshot(
      viewport.width === 1440
        ? "chat-desktop.png"
        : viewport.width === 375
          ? "citation-mobile.png"
          : `chat-${viewport.width}.png`
    );
    evidence.viewports.push({
      width: viewport.width,
      height: viewport.height,
      overflow: false,
      citation_readable: true
    });
    evidence.smoke.citation = true;

    const closeButton = citationContainer.getByRole("button", {
      name: "关闭引用"
    });
    await pressEnter(closeButton);
    await citationContainer.waitFor({ state: "hidden" });
    await expect(sourceButton).toBeFocused();
  }

  inducingNetworkFailure = true;
  await page.route(`**${chatEndpoint}`, route => route.abort("failed"));
  await composer.fill("正式员工年假多少天？请引用资料。");
  await composer.focus();
  await page.keyboard.press("Control+Enter");
  const errorAlert = page.locator(".pdl-chat-composer .el-alert");
  await errorAlert.waitFor();
  await expect(errorAlert.getByRole("button", { name: "重试" })).toBeVisible();
  await expect.poll(() => expectedNetworkFailures.length).toBe(1);
  await page.waitForTimeout(200);
  await screenshot("chat-network-error.png");
  evidence.network_failure = true;
  inducingNetworkFailure = false;
  await page.unroute(`**${chatEndpoint}`);

  await pressEnter(errorAlert.getByRole("button", { name: "重试" }));
  await sources
    .getByRole("button", { name: "[1] 查看来源" })
    .waitFor({ timeout: 60000 });
  await page.getByRole("button", { name: "发送", exact: true }).waitFor();
  await expect(errorAlert).toHaveCount(0);
  evidence.network_recovery = true;
  evidence.expected_network_console_errors = expectedConsoleErrors.length;

  if (errors.length) throw new Error(errors.join(" | "));
  evidence.passed = true;
  fs.writeFileSync(
    path.join(root, "docs/acceptance/release-browser.json"),
    `${JSON.stringify(evidence, null, 2)}\n`
  );
  console.log(
    "PASS RELEASE login, upload, real chat, citations, keyboard, network recovery and 1440/1024/768/375 viewports"
  );
} catch (error) {
  if (page) {
    console.error("RELEASE_BROWSER_ERRORS", errors);
    console.error("RELEASE_BROWSER_URL", page.url());
    await page.screenshot({
      path: path.join(assets, "release-failure.png"),
      fullPage: true,
      animations: "disabled"
    });
  }
  throw error;
} finally {
  if (browser) await browser.close();
}

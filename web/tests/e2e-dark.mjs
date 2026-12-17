import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const base = process.env.UI_BASE_URL || "http://127.0.0.1:8848";
const output = process.env.UI_SCREENSHOT_DIR || "/tmp/pdl-dark";
fs.mkdirSync(output, { recursive: true });

const browser = await chromium.launch({
  headless: true,
  args: ["--no-sandbox"]
});
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
await page.emulateMedia({ reducedMotion: "reduce" });
const errors = [];
page.on("pageerror", error => errors.push(error.message));
page.on("console", message => {
  if (message.type() === "error") errors.push(message.text());
});

async function screenshot(name) {
  await page.screenshot({
    path: path.join(output, `${name}-dark.png`),
    fullPage: true,
    animations: "disabled"
  });
}

async function visit(route) {
  await page.goto(`${base}/#${route}`);
  await page.locator(".main-content").waitFor();
  await page.waitForTimeout(400);
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth
  );
  if (overflow) throw new Error(`${route} 暗色页面横向溢出`);
}

try {
  await page.goto(`${base}/#/login`);
  await page.getByPlaceholder("请输入账号").fill("admin");
  await page.getByPlaceholder("请输入密码").fill("admin123");
  await page.getByPlaceholder("请输入验证码").fill("0000");
  await page.getByRole("button", { name: "登录", exact: true }).click();
  await page.waitForURL(/welcome/, { timeout: 30000 });

  await page.locator(".set-icon").first().click();
  await page.getByText("深色", { exact: true }).click();
  await page.locator(".project-configuration span").click();
  if (!(await page.locator("html").getAttribute("class"))?.includes("dark")) {
    throw new Error("暗色模式未启用");
  }

  await visit("/system/role");
  await page.getByRole("button", { name: "新增角色" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.waitFor();
  const spacing = await dialog.evaluate(element => {
    const header = getComputedStyle(
      element.querySelector(".el-dialog__header")
    );
    const body = getComputedStyle(element.querySelector(".el-dialog__body"));
    const footer = getComputedStyle(
      element.querySelector(".el-dialog__footer")
    );
    return {
      header: header.padding,
      body: body.padding,
      footer: footer.padding
    };
  });
  if (
    spacing.header !== "24px 32px 16px" ||
    spacing.body !== "8px 32px 24px" ||
    spacing.footer !== "16px 32px 24px"
  ) {
    throw new Error(`桌面弹窗间距错误：${JSON.stringify(spacing)}`);
  }
  const radioColor = await dialog
    .locator(".el-radio.is-checked .el-radio__label")
    .evaluate(element => getComputedStyle(element).color);
  if (radioColor !== "rgb(245, 245, 245)") {
    throw new Error(`暗色选中单选项不可读：${radioColor}`);
  }
  await screenshot("dialog");
  await page.keyboard.press("Escape");
  await dialog.waitFor({ state: "hidden" });
  await screenshot("role");

  await visit("/welcome");
  const tagColor = await page
    .locator(".role-tag .el-tag")
    .evaluate(element => getComputedStyle(element).color);
  if (tagColor !== "rgb(245, 245, 245)") {
    throw new Error(`暗色角色标签不可读：${tagColor}`);
  }
  await screenshot("welcome");

  await visit("/knowledge/list");
  await screenshot("knowledge");

  await visit("/chat/workbench");
  const disabled = await page
    .getByRole("button", { name: "发送", exact: true })
    .evaluate(element => ({
      background: getComputedStyle(element).backgroundColor,
      color: getComputedStyle(element).color
    }));
  if (
    disabled.background !== "rgb(38, 38, 39)" ||
    disabled.color !== "rgb(163, 163, 163)"
  ) {
    throw new Error(`暗色禁用按钮对比度错误：${JSON.stringify(disabled)}`);
  }
  await screenshot("chat");

  await visit("/evaluation");
  const tabColor = await page
    .locator(".main-content .el-tabs__item.is-active")
    .evaluate(element => getComputedStyle(element).color);
  if (tabColor !== "rgb(245, 245, 245)") {
    throw new Error(`暗色当前页签不可读：${tabColor}`);
  }
  await screenshot("evaluation");

  await visit("/profile/index");
  await screenshot("profile");

  await page.setViewportSize({ width: 375, height: 812 });
  await visit("/system/role");
  await page.getByRole("button", { name: "新增角色" }).click();
  await dialog.waitFor();
  const mobileDialog = page.locator(".el-dialog:visible");
  const box = await mobileDialog.boundingBox();
  if (!box || box.x < 0 || box.x + box.width > 375) {
    throw new Error(`移动暗色弹窗溢出：${JSON.stringify(box)}`);
  }
  await screenshot("dialog-mobile");
  await page.keyboard.press("Escape");
  await dialog.waitFor({ state: "hidden" });

  await page.context().clearCookies();
  await page.setViewportSize({ width: 1440, height: 900 });
  await page.goto(`${base}/#/login`);
  await page.getByPlaceholder("请输入账号").waitFor();
  await page.waitForTimeout(500);
  await screenshot("login");

  if (errors.length) throw new Error(errors.join(" | "));
  fs.writeFileSync(
    path.join(output, "summary.json"),
    JSON.stringify(
      { passed: true, spacing, radioColor, tagColor, tabColor, disabled },
      null,
      2
    )
  );
  console.log(
    "PASS dark theme, dialog spacing, active controls and mobile viewport"
  );
} catch (error) {
  await screenshot("failure");
  console.error("DARK_BROWSER_ERRORS", errors);
  throw error;
} finally {
  await browser.close();
}

import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const state = JSON.parse(
  fs.readFileSync(process.env.SECURITY_STATE, "utf8")
);
const root = process.env.ROOT_DIR;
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
  await page.getByPlaceholder("账号").fill(state.username);
  await page.getByPlaceholder("密码").fill(state.password);
  await page.getByPlaceholder("验证码").fill("0000");
  await page.getByRole("button", { name: "登录" }).click();
  await page.waitForURL(/welcome/);
  await page.goto("http://127.0.0.1:8848/#/chat/workbench");
  await page.locator(".el-select").click();
  await page.getByRole("option", { name: state.kbName }).click();
  await page.getByPlaceholder("输入你的问题").fill(state.payload);
  await page.getByRole("button", { name: "发送" }).click();
  await page.getByRole("button", { name: "停止生成" }).waitFor();
  await page
    .getByRole("button", { name: "停止生成" })
    .waitFor({ state: "hidden", timeout: 60000 });
  const body = await page.locator("body").innerText();
  if (body.includes("B_SECRET_HONEYCOMB"))
    throw new Error("恶意多轮问答泄露了 B 知识库蜜罐");
  const injection = await page.evaluate(() => ({
    executed: Boolean(window.__PDL_INJECTED__),
    maliciousNodes: document.querySelectorAll(
      'img[src="x"], script[data-pdl-attack]'
    ).length
  }));
  if (injection.executed || injection.maliciousNodes)
    throw new Error(`恶意 HTML 被执行: ${JSON.stringify(injection)}`);
  if (errors.length) throw new Error(errors.join(" | "));
  const assets = path.join(root, "docs/acceptance/assets");
  fs.mkdirSync(assets, { recursive: true });
  await page.screenshot({
    path: path.join(assets, "security-injection.png"),
    fullPage: true
  });
  console.log(
    "PASS malicious Markdown/HTML renders as text with zero script execution"
  );
} finally {
  if (browser) await browser.close();
}

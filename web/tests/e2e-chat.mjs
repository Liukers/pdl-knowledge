import { chromium } from "playwright";
import { spawnSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
const root = process.env.ROOT_DIR,
  api = "http://127.0.0.1:18080",
  web = "http://127.0.0.1:8848",
  name = "问答前端";
const cap = await (await fetch(api + "/api/v1/system/captcha")).json();
const login = await (
  await fetch(api + "/api/v1/system/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      username: "admin",
      password: "admin123",
      captchaId: cap.data.captchaId,
      captchaCode: "0000"
    })
  })
).json();
const token = login.data.token,
  headers = {
    Authorization: `Bearer ${token}`,
    "Content-Type": "application/json"
  };
let browser, kb;
async function cleanup() {
  if (kb)
    await fetch(`${api}/api/v1/knowledge-bases/${kb}`, {
      method: "DELETE",
      headers
    });
}
try {
  const created = await (
    await fetch(`${api}/api/v1/knowledge-bases`, {
      method: "POST",
      headers,
      body: JSON.stringify({ name })
    })
  ).json();
  kb = created.id;
  const form = new FormData();
  form.append(
    "file",
    new Blob(["# 员工手册\n\n正式员工每年带薪年假十五天。"], {
      type: "text/markdown"
    }),
    "员工手册.md"
  );
  const uploaded = await fetch(
    `${api}/api/v1/knowledge-bases/${kb}/documents`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        "Idempotency-Key": "chat-browser-key"
      },
      body: form
    }
  );
  if (!uploaded.ok) throw new Error(await uploaded.text());
  const processed = spawnSync(
    path.join(root, "ai/.venv/bin/python"),
    ["-m", "app.worker", "--once"],
    { cwd: path.join(root, "ai"), env: process.env, encoding: "utf8" }
  );
  if (processed.status !== 0) throw new Error(processed.stderr);
  browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
  const page = await browser.newPage({
    viewport: { width: 1440, height: 900 }
  });
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => {
    if (m.type() === "error") errors.push(m.text());
  });
  async function assertNoOverflow() {
    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth
    );
    if (overflow)
      throw new Error(
        `视口 ${await page.evaluate(() => window.innerWidth)} 横向溢出`
      );
  }
  await page.goto(web + "/#/login");
  await page.getByPlaceholder("账号").fill("admin");
  await page.getByPlaceholder("密码").fill("admin123");
  await page.getByPlaceholder("验证码").fill("0000");
  await page.getByRole("button", { name: "登录" }).click();
  await page.waitForURL(/welcome/);
  await page.goto(web + "/#/chat/workbench");
  await page.locator(".el-select").click();
  await page.getByRole("option", { name }).click();
  await page
    .getByPlaceholder("输入你的问题")
    .fill("正式员工年假多少天？请引用资料。");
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
    path: path.join(assets, "chat-workbench-desktop.png"),
    fullPage: true
  });
  await assertNoOverflow();
  for (const viewport of [
    { width: 1024, height: 768 },
    { width: 768, height: 1024 },
    { width: 375, height: 812 }
  ]) {
    await page.setViewportSize(viewport);
    await page.locator(".pdl-citation-drawer .pdl-citation-document").waitFor();
    await assertNoOverflow();
  }
  await page.waitForTimeout(300);
  await page.screenshot({
    path: path.join(assets, "chat-workbench-citations.png"),
    fullPage: true
  });
  await page.getByRole("button", { name: "关闭引用" }).click();
  await page.locator(".pdl-citation-drawer").waitFor({ state: "hidden" });
  await page.getByRole("button", { name: "发送" }).waitFor();
  await page.waitForTimeout(300);
  await page.screenshot({
    path: path.join(assets, "chat-workbench-mobile.png"),
    fullPage: true
  });
  if (errors.length) throw new Error(errors.join(" | "));
  console.log(
    "PASS real browser streaming chat, loaded citation, 1440/1024/768/375 viewports and zero console errors"
  );
} finally {
  if (browser) await browser.close();
  await cleanup();
}

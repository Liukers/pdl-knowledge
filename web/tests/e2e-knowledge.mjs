import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const root = process.env.ROOT_DIR;
const baseAPI = "http://127.0.0.1:18080";
const baseWeb = "http://127.0.0.1:8848";
const name = "知识库前端验收";
const assets = path.join(root, "docs/acceptance/assets");
fs.mkdirSync(assets, { recursive: true });
const sample = path.join("/tmp", "knowledge-sample.md");
fs.writeFileSync(sample, "# 前端验收\n\n真实浏览器上传。");

async function loginToken() {
  const captcha = await (
    await fetch(baseAPI + "/api/v1/system/captcha")
  ).json();
  const response = await fetch(baseAPI + "/api/v1/system/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      username: "admin",
      password: "admin123",
      captchaId: captcha.data.captchaId,
      captchaCode: "0000"
    })
  });
  return (await response.json()).data.token;
}
const token = await loginToken();
const headers = {
  Authorization: `Bearer ${token}`,
  "Content-Type": "application/json"
};
let browser;
let page;
let kbId;
const errors = [];
try {
  browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
  page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => {
    if (message.type() === "error") errors.push(message.text());
  });
  await page.goto(baseWeb + "/#/login");
  await page.getByPlaceholder("账号").fill("admin");
  await page.getByPlaceholder("密码").fill("admin123");
  await page.getByPlaceholder("验证码").fill("0000");
  await page.getByRole("button", { name: "登录" }).click();
  await page.waitForURL(/welcome/, { timeout: 15000 });
  await page.goto(baseWeb + "/#/knowledge/list");
  await page.getByRole("button", { name: "新建知识库" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.locator("input").fill(name);
  await dialog.locator("textarea").fill("真实浏览器验收");
  await dialog.getByRole("button", { name: "保存" }).click();
  await page.getByText(name).waitFor();
  await page.getByRole("dialog").waitFor({ state: "hidden" });
  await page.waitForTimeout(3200);
  await page.screenshot({
    path: path.join(assets, "knowledge-list.png"),
    fullPage: true
  });
  const row = page.getByRole("row", { name: new RegExp(name) });
  await row.getByRole("button", { name: "进入" }).click();
  await page.getByLabel("选择文档").setInputFiles(sample);
  await page.getByRole("button", { name: "上传", exact: true }).click();
  await page.getByText("上传成功").waitFor();
  await page.locator("tbody").getByText("knowledge-sample.md").waitFor();
  await page.waitForTimeout(3200);
  await page.screenshot({
    path: path.join(assets, "knowledge-detail.png"),
    fullPage: true
  });
  await page.getByRole("tab", { name: "成员" }).click();
  await page.getByRole("button", { name: "保存成员" }).waitFor();
  await page.getByRole("button", { name: "添加成员" }).click();
  await page.getByText("有未保存的成员变更").waitFor();
  await page.getByRole("button", { name: "保存成员" }).click();
  await page
    .locator(".pdl-field-error")
    .getByText("请选择用户", { exact: true })
    .waitFor();
  await page.screenshot({
    path: path.join(assets, "knowledge-members.png"),
    fullPage: true
  });
  await page.getByRole("button", { name: "取消" }).click();
  await page.getByText("有未保存的成员变更").waitFor({ state: "hidden" });
  await page.setViewportSize({ width: 375, height: 812 });
  await page.locator(".app-wrapper.mobile").waitFor();
  await page.waitForTimeout(350);
  await page.getByText("此管理功能请在桌面端操作").waitFor();
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth
  );
  if (overflow) throw new Error("移动管理页横向溢出");
  await page.screenshot({
    path: path.join(assets, "knowledge-mobile.png"),
    fullPage: true
  });
  if (errors.length) throw new Error("浏览器控制台错误: " + errors.join(" | "));
  const list = await (
    await fetch(
      baseAPI + "/api/v1/knowledge-bases?search=" + encodeURIComponent(name),
      { headers }
    )
  ).json();
  kbId = list.items[0].id;
  console.log(
    "PASS real browser login, create, upload, member validation/cancel, mobile guide and zero console errors"
  );
} catch (error) {
  if (page) {
    console.error("BROWSER_ERRORS", errors);
    console.error("BROWSER_URL", page.url());
    console.error(
      "BROWSER_BODY",
      (await page.locator("body").innerText()).slice(0, 2000)
    );
    await page.screenshot({
      path: path.join(assets, "knowledge-error.png"),
      fullPage: true
    });
  }
  throw error;
} finally {
  if (browser) await browser.close();
  if (kbId) {
    await fetch(baseAPI + `/api/v1/knowledge-bases/${kbId}`, {
      method: "DELETE",
      headers
    });
  } else {
    const list = await (
      await fetch(
        baseAPI + "/api/v1/knowledge-bases?search=" + encodeURIComponent(name),
        { headers }
      )
    ).json();
    for (const item of list.items || [])
      await fetch(baseAPI + `/api/v1/knowledge-bases/${item.id}`, {
        method: "DELETE",
        headers
      });
  }
  fs.rmSync(sample, { force: true });
}

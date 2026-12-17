import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";

const base = process.env.UI_BASE_URL || "http://127.0.0.1:8848";
const output = process.env.UI_SCREENSHOT_DIR || "/tmp/pdl-ui-consistency";
fs.mkdirSync(output, { recursive: true });

const browser = await chromium.launch({
  headless: true,
  args: ["--no-sandbox"]
});
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
await page.emulateMedia({ reducedMotion: "reduce" });
const errors = [];
const visited = [];
page.on("pageerror", error => errors.push(error.message));
page.on("console", message => {
  if (message.type() === "error") errors.push(message.text());
});

async function screenshot(name) {
  await page.screenshot({
    path: path.join(output, `${name}.png`),
    fullPage: true,
    animations: "disabled"
  });
}

async function visit(route, name) {
  console.log(`VISIT ${name}`);
  await page.goto(`${base}/#${route}`);
  await page.locator(".main-content").waitFor();
  await page.waitForTimeout(500);
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth
  );
  if (overflow) throw new Error(`${name} 页面横向溢出`);
  visited.push(name);
}

async function assertEvaluationControlsContained() {
  const card = await page.locator(".desktop-only").boundingBox();
  const controls = await page
    .locator(".pdl-evaluation-form > *, .pdl-run-actions .el-select")
    .evaluateAll(elements =>
      elements.map(element => {
        const rect = element.getBoundingClientRect();
        return { left: rect.left, right: rect.right };
      })
    );
  if (
    !card ||
    controls.some(
      control => control.left < card.x || control.right > card.x + card.width
    )
  ) {
    throw new Error("评测选择器或操作按钮超出卡片边界");
  }
}

try {
  await page.goto(`${base}/#/login`);
  await page.getByPlaceholder("请输入账号").waitFor();
  await screenshot("login-desktop");
  await page.getByRole("button", { name: "登录", exact: true }).click();
  await page.waitForFunction(
    () => document.querySelectorAll(".el-form-item__error").length === 3
  );
  await page.getByPlaceholder("请输入账号").fill("admin");
  await page.getByPlaceholder("请输入密码").fill("admin123");
  await page.getByPlaceholder("请输入验证码").fill("0000");
  await page.getByRole("button", { name: "登录", exact: true }).click();
  await page.waitForURL(/welcome/, { timeout: 30000 });

  const welcomeStyle = await page.locator(".welcome-card").evaluate(element => {
    const style = getComputedStyle(element);
    return {
      backgroundImage: style.backgroundImage,
      borderRadius: style.borderRadius,
      color: style.color
    };
  });
  if (welcomeStyle.backgroundImage !== "none") {
    throw new Error("首页仍包含渐变背景");
  }
  const quickLinks = page.locator("button.quick-link-item");
  if (!(await quickLinks.count())) throw new Error("首页缺少快捷入口");
  await quickLinks.first().focus();
  if (
    !(await quickLinks
      .first()
      .evaluate(element => element === document.activeElement))
  ) {
    throw new Error("快捷入口无法通过键盘聚焦");
  }
  await screenshot("welcome-desktop");

  await visit("/knowledge/list", "知识库列表");
  const knowledgeMenuIcon = page
    .locator(".el-menu-item")
    .filter({ hasText: "知识库列表" })
    .first()
    .locator(".sub-menu-icon svg");
  if (!(await knowledgeMenuIcon.count())) throw new Error("知识库菜单图标缺失");
  const searchBox = await page.getByPlaceholder("搜索知识库").boundingBox();
  const createBox = await page
    .getByRole("button", { name: "新建知识库" })
    .boundingBox();
  if (!searchBox || !createBox || Math.abs(searchBox.y - createBox.y) > 1) {
    throw new Error("知识库搜索与操作按钮未保持同一行");
  }
  const statusDot = await page
    .locator(".pdl-status")
    .first()
    .evaluate(element => getComputedStyle(element, "::before").width);
  if (statusDot !== "6px") throw new Error("知识库状态缺少统一圆点");
  const operationAlignment = await page
    .locator(".el-table__body tr")
    .first()
    .locator("td")
    .last()
    .locator(".cell")
    .evaluate(element => getComputedStyle(element).textAlign);
  if (operationAlignment !== "right") throw new Error("知识库操作列未右对齐");
  const knowledgeBox = await page.locator(".desktop-only").boundingBox();
  const pageContainerStyle = await page
    .locator(".main-content")
    .evaluate(element => getComputedStyle(element).margin);
  const knowledgeStyle = await page
    .locator(".desktop-only")
    .evaluate(element => {
      const style = getComputedStyle(element);
      return {
        borderRadius: style.borderRadius,
        borderTopWidth: style.borderTopWidth
      };
    });
  await screenshot("knowledge-desktop");
  await page.getByRole("button", { name: "新建知识库" }).click();
  const dialogSpacing = await page.getByRole("dialog").evaluate(element => {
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
    dialogSpacing.header !== "24px 32px 16px" ||
    dialogSpacing.body !== "8px 32px 24px" ||
    dialogSpacing.footer !== "16px 32px 24px"
  ) {
    throw new Error(`亮色桌面弹窗间距错误：${JSON.stringify(dialogSpacing)}`);
  }
  await page.getByRole("dialog").getByRole("button", { name: "保存" }).click();
  await page.getByText("请输入知识库名称", { exact: true }).waitFor();
  await page.keyboard.press("Escape");
  await page.getByPlaceholder("搜索知识库").fill("__ui_no_match__");
  await page.getByRole("button", { name: "查询" }).click();
  await page.getByText("没有匹配的知识库", { exact: true }).waitFor();
  await page.getByRole("button", { name: "清除搜索" }).click();
  await page.locator(".pdl-knowledge-name").first().waitFor();

  await visit("/chat/workbench", "问答工作台");
  const chatMenuIcon = page
    .locator(".el-menu-item")
    .filter({ hasText: "问答工作台" })
    .first()
    .locator(".sub-menu-icon svg");
  if (!(await chatMenuIcon.count())) throw new Error("问答菜单图标缺失");
  const chatBox = await page.locator(".pdl-page-chat").boundingBox();
  const chatStyle = await page.locator(".pdl-page-chat").evaluate(element => {
    const style = getComputedStyle(element);
    return {
      borderRadius: style.borderRadius,
      borderTopWidth: style.borderTopWidth
    };
  });
  if (
    !knowledgeBox ||
    !chatBox ||
    Math.abs(knowledgeBox.x - chatBox.x) > 1 ||
    pageContainerStyle !==
      (await page
        .locator(".main-content")
        .evaluate(element => getComputedStyle(element).margin)) ||
    knowledgeStyle.borderRadius !== chatStyle.borderRadius ||
    knowledgeStyle.borderTopWidth !== chatStyle.borderTopWidth
  ) {
    throw new Error(
      `知识库与问答页外容器不一致：${JSON.stringify({ knowledgeBox, chatBox, knowledgeStyle, chatStyle, pageContainerStyle })}`
    );
  }
  await screenshot("chat-desktop");

  await visit("/evaluation", "评测中心");
  await assertEvaluationControlsContained();
  if ((await page.locator(".desktop-only > .pdl-page-header").count()) !== 0) {
    throw new Error("评测中心仍保留占空间的页面内标题区");
  }
  await page
    .getByRole("heading", { name: "导入金标准数据集", exact: true })
    .waitFor();
  await page.getByRole("heading", { name: "评测运行", exact: true }).waitFor();
  const tabHeaderBox = await page
    .locator(".main-content .el-tabs__header")
    .boundingBox();
  const importHeadingBox = await page
    .getByRole("heading", { name: "导入金标准数据集", exact: true })
    .boundingBox();
  if (
    !tabHeaderBox ||
    !importHeadingBox ||
    importHeadingBox.y - (tabHeaderBox.y + tabHeaderBox.height) < 24
  ) {
    throw new Error("评测页签与数据集区块标题间距不足");
  }
  await page.getByText("选择 JSON 文件", { exact: true }).waitFor();
  const goldenFile = path.join(output, "golden.json");
  fs.writeFileSync(goldenFile, "[]");
  await page.getByLabel("金标准 JSON 文件").setInputFiles(goldenFile);
  await page.getByText("golden.json", { exact: true }).waitFor();
  await page.getByRole("tab", { name: "审计查询" }).click();
  await page.getByRole("tab", { name: "运行观测" }).click();
  await page.getByRole("tab", { name: "评测运行" }).click();
  await screenshot("evaluation-desktop");

  await visit("/profile/index", "个人中心");
  await page.getByText("基本信息", { exact: true }).waitFor();
  await screenshot("profile-desktop");

  await visit("/system/user", "用户管理");
  if ((await page.getByRole("button", { name: "批量删除" }).count()) !== 0) {
    throw new Error("未选择用户时批量操作仍占用工具栏");
  }
  const numericAlignment = await page
    .locator(".el-table__body tr")
    .first()
    .locator("td")
    .nth(1)
    .locator(".cell")
    .evaluate(element => getComputedStyle(element).textAlign);
  if (numericAlignment !== "right") throw new Error("用户 ID 未右对齐");
  const firstUserRow = page.locator(".el-table__body tr").first();
  const userStatusBox = await firstUserRow.locator("td").nth(7).boundingBox();
  const userOperationBox = await firstUserRow
    .locator("td")
    .last()
    .boundingBox();
  if (
    !userStatusBox ||
    !userOperationBox ||
    userStatusBox.x + userStatusBox.width > userOperationBox.x + 1
  ) {
    throw new Error("用户状态列仍被固定操作列遮挡");
  }
  const userActionY = await page
    .locator(".el-table__body tr")
    .nth(1)
    .locator("td")
    .last()
    .locator("button")
    .evaluateAll(elements =>
      elements.map(element => element.getBoundingClientRect().y)
    );
  if (Math.max(...userActionY) - Math.min(...userActionY) > 1) {
    throw new Error("用户操作按钮发生换行");
  }
  const actionCell = page
    .locator(".el-table__body tr")
    .nth(1)
    .locator("td")
    .last();
  const actionCellBox = await actionCell.boundingBox();
  const lastActionBox = await actionCell.locator("button").last().boundingBox();
  if (
    !actionCellBox ||
    !lastActionBox ||
    lastActionBox.x + lastActionBox.width >
      actionCellBox.x + actionCellBox.width - 8
  ) {
    throw new Error("用户最后一个操作按钮被单元格裁切");
  }
  const firstUserCheckbox = page
    .locator(".el-table__body tr")
    .first()
    .locator(".el-checkbox");
  await firstUserCheckbox.click();
  await page.getByRole("button", { name: "批量删除" }).waitFor();
  await firstUserCheckbox.click();
  await page
    .getByRole("button", { name: "批量删除" })
    .waitFor({ state: "hidden" });
  if (
    (await page.locator(".el-table--border, .el-table--striped").count()) !== 0
  ) {
    throw new Error("用户表格仍有重网格或斑马纹");
  }
  await screenshot("user-desktop");

  await visit("/system/role", "角色管理");
  await page.getByText("内置角色，仅可查看", { exact: true }).waitFor();
  if (
    (await page.locator(".el-table--border, .el-table--striped").count()) !== 0
  ) {
    throw new Error("角色表格仍有重网格或斑马纹");
  }
  const searchButton = page.getByRole("button", { name: "搜索", exact: true });
  if (
    (await searchButton.getAttribute("class"))?.includes("el-button--primary")
  ) {
    throw new Error("搜索仍错误使用主按钮");
  }
  const activeMenuBackground = await page
    .locator(".el-menu-item.is-active")
    .first()
    .evaluate(element => getComputedStyle(element, "::before").backgroundColor);
  if (activeMenuBackground !== "rgb(245, 245, 245)") {
    throw new Error(`菜单选中态不是浅灰：${activeMenuBackground}`);
  }
  const ordinaryRole = page.getByRole("row", { name: /普通用户/ });
  const editColor = await ordinaryRole
    .getByRole("button", { name: "编辑" })
    .evaluate(element => getComputedStyle(element).color);
  const permissionColor = await ordinaryRole
    .getByRole("button", { name: "权限" })
    .evaluate(element => getComputedStyle(element).color);
  if (editColor !== permissionColor)
    throw new Error("编辑与权限操作颜色不一致");
  await screenshot("role-desktop");

  const systemPages = [
    ["/system/menu", "菜单管理"],
    ["/system/setting", "系统设置"],
    ["/system/log/operation", "操作日志"],
    ["/system/log/login", "登录日志"],
    ["/system/online", "在线用户"],
    ["/system/dict", "字典管理"],
    ["/system/monitor", "服务监控"]
  ];
  for (const [route, name] of systemPages) await visit(route, name);
  await screenshot("monitor-desktop");

  await page.setViewportSize({ width: 1024, height: 768 });
  await visit("/evaluation", "评测中心 1024");
  await assertEvaluationControlsContained();

  await page.setViewportSize({ width: 768, height: 1024 });
  await visit("/knowledge/list", "知识库列表 768");
  await visit("/chat/workbench", "问答工作台 768");
  await visit("/evaluation", "评测中心 768");
  await assertEvaluationControlsContained();

  await page.setViewportSize({ width: 375, height: 812 });
  await visit("/welcome", "首页 375");
  await screenshot("welcome-mobile");
  await visit("/knowledge/list", "知识库列表 375");
  await page.locator(".mobile-desktop-guide").waitFor();
  if (await page.locator(".desktop-only").isVisible()) {
    throw new Error("移动知识库未显示桌面端引导");
  }
  await visit("/chat/workbench", "问答工作台 375");
  const composerBox = await page.locator(".pdl-chat-composer").boundingBox();
  if (!composerBox || composerBox.y + composerBox.height > 813) {
    throw new Error("移动问答输入区超出视口");
  }
  await screenshot("chat-mobile");
  await visit("/profile/index", "个人中心 375");
  await page.getByText("基本信息", { exact: true }).waitFor();
  const columns = await page.locator(".el-col").evaluateAll(elements =>
    elements.slice(0, 2).map(element => {
      const rect = element.getBoundingClientRect();
      return { x: rect.x, y: rect.y };
    })
  );
  if (columns.length !== 2 || columns[1].y <= columns[0].y) {
    throw new Error(`个人中心移动视口未切换为单列：${JSON.stringify(columns)}`);
  }

  await page.context().clearCookies();
  await page.evaluate(() => localStorage.clear());
  await page.goto(`${base}/#/login`);
  await page.getByPlaceholder("请输入账号").waitFor();
  await screenshot("login-mobile");

  if (errors.length) throw new Error(errors.join(" | "));
  fs.writeFileSync(
    path.join(output, "summary.json"),
    JSON.stringify(
      { passed: true, visited, welcomeStyle, knowledgeStyle, chatStyle },
      null,
      2
    )
  );
  console.log(`PASS UI consistency: ${visited.length} page/viewport checks`);
} catch (error) {
  await screenshot("failure");
  console.error("UI_BROWSER_ERRORS", errors);
  throw error;
} finally {
  await browser.close();
}

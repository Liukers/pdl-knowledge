import { chromium } from "playwright";
import fs from "node:fs";
import path from "node:path";
import { isDeepStrictEqual } from "node:util";

const root = process.env.ROOT_DIR;
const tmp = process.env.TMP_DIR;
const phase = process.env.PROVIDER_PHASE;
const api = "http://127.0.0.1:18080";
const ai = "http://127.0.0.1:18000";
const web = "http://127.0.0.1:8848";
const statePath =
  process.env.PRODUCT08_STATE_PATH || path.join(tmp, "product-08-state.json");
const reportPath = path.join(
  root,
  "docs/acceptance/PRODUCT-provider-status.json"
);
const state = fs.existsSync(statePath)
  ? JSON.parse(fs.readFileSync(statePath, "utf8"))
  : {};
const suffix = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
let browser;

async function login(username, password) {
  state.tokens ||= {};
  if (state.tokens[username]) return state.tokens[username];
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
  state.tokens[username] = result.data.token;
  saveState();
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
  const response = await fetch(`${api}${route}`, {
    ...options,
    headers
  });
  const body = await response.json();
  if (!response.ok)
    throw new Error(`${response.status} ${body.message || route}`);
  return body;
}
function saveState() {
  fs.writeFileSync(statePath, JSON.stringify(state), { mode: 0o600 });
}
function saveEvidence(summary) {
  const evidence = fs.existsSync(reportPath)
    ? JSON.parse(fs.readFileSync(reportPath, "utf8"))
    : {};
  evidence[phase] = summary;
  if (phase === "recovery") evidence.passed = true;
  fs.writeFileSync(reportPath, JSON.stringify(evidence, null, 2));
}
function assertNoCredentials(value) {
  const serialized = typeof value === "string" ? value : JSON.stringify(value);
  for (const secret of [
    process.env.PDL_CHAT_API_KEY,
    process.env.PDL_EMBEDDING_API_KEY
  ]) {
    if (secret && secret.length >= 8 && serialized.includes(secret))
      throw new Error("Provider 响应包含当前凭据");
  }
  if (/"(?:api_?key|authorization|secret|password)"\s*:/i.test(serialized))
    throw new Error("Provider 响应包含禁止的凭据字段");
}
async function statuses(expected) {
  const healthResponse = await fetch(`${ai}/internal/health`, {
    headers: {
      "X-Service-Token": process.env.PDL_SERVICE_TOKEN,
      "X-Request-ID": crypto.randomUUID()
    }
  });
  const health = await healthResponse.json();
  const goResponse = await fetch(`${api}/api/v1/system/providers/status`, {
    headers: { Authorization: `Bearer ${token}` }
  });
  const go = await goResponse.json();
  if (!healthResponse.ok || !goResponse.ok)
    throw new Error("Provider 健康或 Go 状态接口不可用");
  assertNoCredentials(health);
  assertNoCredentials(go);
  for (const [kind, status] of Object.entries(expected)) {
    if (
      health.checks[`${kind}_provider`] !== status ||
      health.providers[kind].status !== status ||
      go.providers[kind].status !== status
    ) {
      throw new Error(`${kind} 状态在健康检查和 Go 展示不一致`);
    }
    if (!health.providers[kind].reason || !health.providers[kind].guidance)
      throw new Error(`${kind} 缺少状态依据或修复指引`);
    if (!isDeepStrictEqual(health.providers[kind], go.providers[kind])) {
      throw new Error(`${kind} 健康检查与系统设置状态快照不一致`);
    }
  }
  return { health: health.checks, go: go.providers };
}
async function ask(question = "正式员工年假多少天？请引用资料。") {
  const conversation = await request("/api/v1/conversations", {
    method: "POST",
    body: JSON.stringify({ title: `Provider-${phase}-${suffix}` })
  });
  const response = await fetch(`${api}/api/v1/chat/completions`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json"
    },
    body: JSON.stringify({
      conversation_id: conversation.id,
      question,
      kb_ids: [state.kbID]
    })
  });
  const body = await response.text();
  assertNoCredentials(body);
  if (!response.ok) throw new Error(`问答 HTTP ${response.status}`);
  return body;
}
function errorEvent(body) {
  const block = body
    .split("\n\n")
    .find(value => value.startsWith("event: error"));
  if (!block) throw new Error("问答缺少 SSE error 事件");
  return JSON.parse(
    block
      .split("\n")
      .find(value => value.startsWith("data:"))
      .slice(5)
  );
}
const labels = {
  not_configured: "未配置",
  placeholder: "占位配置",
  configured_unverified: "已配置，未验证",
  available: "真实请求可用",
  unavailable: "最近调用失败"
};
async function verifyBrowser(expected) {
  browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
  const storageState = path.join(tmp, "product-08-browser-state.json");
  const hasStoredSession = fs.existsSync(storageState);
  const context = await browser.newContext({
    viewport: { width: 1440, height: 1000 },
    ...(hasStoredSession ? { storageState } : {})
  });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => {
    if (message.type() === "error") errors.push(message.text());
  });
  if (hasStoredSession) {
    await page.goto(`${web}/#/system/setting`);
  } else {
    await page.goto(`${web}/#/login`);
    await page.getByPlaceholder("请输入账号").fill("admin");
    await page.getByPlaceholder("请输入密码").fill("admin123");
    await page.getByPlaceholder("请输入验证码").fill("0000");
    await page.getByRole("button", { name: "登录", exact: true }).click();
    await page.waitForURL(/welcome/, { timeout: 30000 });
    await context.storageState({ path: storageState });
    fs.chmodSync(storageState, 0o600);
    await page.goto(`${web}/#/system/setting`);
  }
  await page.getByRole("tab", { name: "模型状态", exact: true }).click();
  for (const [kind, status] of Object.entries(expected)) {
    const card = page.locator(`[data-provider='${kind}']`);
    await card.getByText(labels[status], { exact: true }).waitFor();
    if (
      !(await card.textContent()).includes("修复") &&
      status !== "available"
    ) {
      if (!(await card.textContent()).includes("请"))
        throw new Error(`${kind} 页面缺少修复指引`);
    }
  }
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > window.innerWidth + 1
  );
  if (overflow || errors.length)
    throw new Error(`模型状态页面异常: ${errors.join(" | ")}`);
  const assets = path.join(root, "docs/acceptance/assets");
  fs.mkdirSync(assets, { recursive: true });
  await page.screenshot({
    path: path.join(assets, `PRODUCT-provider-${phase}.png`),
    fullPage: true
  });
  await browser.close();
  browser = undefined;
  return { browser_errors: errors.length, horizontal_overflow: overflow };
}
async function ensureReadyDocument() {
  if (state.documentID) return;
  const form = new FormData();
  form.append(
    "file",
    new Blob(
      [
        "# 员工手册\n## 休假\n正式员工每年带薪年假十五天。\n\n## 报销\n报销需要提交真实票据。"
      ],
      { type: "text/markdown" }
    ),
    "provider-status.md"
  );
  const uploaded = await request(
    `/api/v1/knowledge-bases/${state.kbID}/documents`,
    {
      method: "POST",
      headers: { "Idempotency-Key": `provider-${suffix}` },
      body: form
    }
  );
  state.documentID = uploaded.document_id;
  saveState();
  for (let attempt = 0; attempt < 120; attempt++) {
    const documents = await request(
      `/api/v1/knowledge-bases/${state.kbID}/documents`
    );
    const document = documents.items.find(item => item.id === state.documentID);
    if (document?.status === "ready") return;
    if (document?.status === "failed") throw new Error(document.failure_reason);
    await new Promise(resolve => setTimeout(resolve, 500));
  }
  throw new Error("真实 Embedding 文档未及时就绪");
}

try {
  if (phase === "cleanup") {
    if (state.userID)
      await request(`/api/v1/system/users/${state.userID}`, {
        method: "DELETE"
      });
    if (state.kbID)
      await request(`/api/v1/knowledge-bases/${state.kbID}`, {
        method: "DELETE"
      });
  } else if (phase === "not_configured") {
    if (fs.existsSync(reportPath)) fs.rmSync(reportPath);
    const kb = await request("/api/v1/knowledge-bases", {
      method: "POST",
      body: JSON.stringify({
        name: `Provider状态-${suffix}`,
        description: "配置矩阵与真实调用状态验收"
      })
    });
    state.kbID = kb.id;
    const roles = await request("/api/v1/system/roles/options");
    const normalRole = roles.data.find(
      item => item.roleCode === "user" || item.roleName === "普通用户"
    );
    const username = `p08_${suffix.replaceAll("-", "_")}`;
    const password = "Provider-Test-123";
    const created = await request("/api/v1/system/users", {
      method: "POST",
      body: JSON.stringify({
        username,
        password,
        roleId: normalRole.id,
        status: 1
      })
    });
    state.userID = created.data;
    state.username = username;
    state.password = password;
    saveState();
    const expected = {
      chat: "not_configured",
      embedding: "not_configured"
    };
    const snapshots = await statuses(expected);
    const event = errorEvent(await ask());
    if (
      event.code !== "PROVIDER_NOT_CONFIGURED" ||
      !event.message.includes("Chat") ||
      !event.message.includes("deploy/.env") ||
      !event.request_id
    ) {
      throw new Error("未配置 Chat 的 SSE 错误或指引不正确");
    }
    const guestToken = await login(username, password);
    const forbidden = await fetch(`${api}/api/v1/system/providers/status`, {
      headers: { Authorization: `Bearer ${guestToken}` }
    });
    const unauthenticated = await fetch(
      `${api}/api/v1/system/providers/status`
    );
    const forbiddenBody = await forbidden.json();
    const unauthenticatedBody = await unauthenticated.json();
    if (
      forbidden.status !== 200 ||
      forbiddenBody.code !== 2001 ||
      unauthenticated.status !== 200 ||
      unauthenticatedBody.code !== 2000
    ) {
      throw new Error("模型状态接口权限矩阵错误");
    }
    const ui = await verifyBrowser(expected);
    saveEvidence({
      statuses: snapshots.health,
      sse_code: event.code,
      forbidden_http: forbidden.status,
      forbidden_code: forbiddenBody.code,
      unauthenticated_http: unauthenticated.status,
      unauthenticated_code: unauthenticatedBody.code,
      ...ui
    });
  } else if (phase === "placeholder") {
    const expected = { chat: "placeholder", embedding: "placeholder" };
    const snapshots = await statuses(expected);
    const event = errorEvent(await ask());
    if (
      event.code !== "PROVIDER_NOT_CONFIGURED" ||
      !event.message.includes("Chat")
    )
      throw new Error("占位 Chat 被误当作真实配置");
    const ui = await verifyBrowser(expected);
    saveEvidence({ statuses: snapshots.health, sse_code: event.code, ...ui });
  } else if (phase === "configured_unverified") {
    const expected = {
      chat: "configured_unverified",
      embedding: "configured_unverified"
    };
    const before = await statuses(expected);
    const event = errorEvent(await ask());
    if (event.code === "PROVIDER_NOT_CONFIGURED")
      throw new Error("自定义合法 Key 被固定长度或格式规则误拒");
    const afterExpected = {
      chat: "configured_unverified",
      embedding: "unavailable"
    };
    const after = await statuses(afterExpected);
    const ui = await verifyBrowser(afterExpected);
    saveEvidence({
      before: before.health,
      after: after.health,
      sse_code: event.code,
      custom_short_key_accepted: true,
      ...ui
    });
  } else if (phase === "embedding_placeholder") {
    const expected = {
      chat: "configured_unverified",
      embedding: "placeholder"
    };
    const snapshots = await statuses(expected);
    const event = errorEvent(await ask());
    if (
      event.code !== "PROVIDER_NOT_CONFIGURED" ||
      !event.message.includes("Embedding")
    )
      throw new Error("占位 Embedding 的 SSE 指引不正确");
    const ui = await verifyBrowser(expected);
    saveEvidence({ statuses: snapshots.health, sse_code: event.code, ...ui });
  } else if (phase === "available") {
    await ensureReadyDocument();
    const body = await ask();
    if (
      !body.includes("event: citations") ||
      !/"outcome"\s*:\s*"answered"/.test(body)
    )
      throw new Error("真实 Provider 未完成可引用问答");
    const expected = { chat: "available", embedding: "available" };
    const snapshots = await statuses(expected);
    const ui = await verifyBrowser(expected);
    saveEvidence({
      statuses: snapshots.health,
      real_answered: true,
      real_citations: true,
      ...ui
    });
  } else if (phase === "unavailable") {
    await statuses({
      chat: "configured_unverified",
      embedding: "configured_unverified"
    });
    const event = errorEvent(await ask());
    if (event.code !== "PROVIDER_ERROR")
      throw new Error("真实 Chat 调用失败未返回 PROVIDER_ERROR");
    const expected = { chat: "unavailable", embedding: "available" };
    const snapshots = await statuses(expected);
    const ui = await verifyBrowser(expected);
    saveEvidence({
      statuses: snapshots.health,
      sse_code: event.code,
      real_call_failure_recorded: true,
      ...ui
    });
  } else if (phase === "recovery") {
    const body = await ask();
    if (!/"outcome"\s*:\s*"answered"/.test(body))
      throw new Error("恢复真实配置后问答仍不可用");
    const expected = { chat: "available", embedding: "available" };
    const snapshots = await statuses(expected);
    const ui = await verifyBrowser(expected);
    saveEvidence({
      statuses: snapshots.health,
      recovered_answered: true,
      ...ui
    });
  } else {
    throw new Error(`未知验收阶段: ${phase}`);
  }
} finally {
  if (browser) await browser.close();
}

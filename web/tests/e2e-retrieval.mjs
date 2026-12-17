import { chromium } from "playwright";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";

const root = process.env.ROOT_DIR;
const tmp = process.env.TMP_DIR;
const api = "http://127.0.0.1:18080";
const web = "http://127.0.0.1:8848";
const suffix = `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 7)}`;
const kbName = `检索测试-${suffix}`;
const question = "正式员工年假多少天？请引用资料。";
const lowQuestion = `zxqv 无关量子香蕉 ${suffix}`;
const debugOnlyQuestion = `仅调试问题 ${suffix}`;
let browser;

async function login(username, password) {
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
  return result.data.token;
}
const token = await login("admin", "admin123");
const headers = {
  Authorization: `Bearer ${token}`,
  "Content-Type": "application/json"
};
async function request(route, options = {}, authToken = token) {
  const requestHeaders = {
    Authorization: `Bearer ${authToken}`,
    "Content-Type": "application/json",
    ...options.headers
  };
  if (options.body instanceof FormData) delete requestHeaders["Content-Type"];
  const response = await fetch(`${api}${route}`, {
    ...options,
    headers: requestHeaders
  });
  const body = await response.json();
  if (!response.ok)
    throw new Error(`${response.status} ${body.message || route}`);
  return body;
}
async function retrieval(kbID, value, authToken = token) {
  return request(
    `/api/v1/knowledge-bases/${kbID}/retrieval-test`,
    {
      method: "POST",
      body: JSON.stringify({ question: value })
    },
    authToken
  );
}
const kb = await request("/api/v1/knowledge-bases", {
  method: "POST",
  body: JSON.stringify({
    name: kbName,
    description: "真实检索轨迹和调试隔离验收"
  })
});
const empty = await retrieval(kb.id, question);
if (empty.candidate_count !== 0 || empty.selected_count !== 0)
  throw new Error("空知识库召回应为空");

const form = new FormData();
const source = fs.readFileSync(
  path.join(root, "tests/fixtures/golden-source.md")
);
form.append(
  "file",
  new Blob([source], { type: "text/markdown" }),
  "golden-source.md"
);
await request(`/api/v1/knowledge-bases/${kb.id}/documents`, {
  method: "POST",
  headers: { "Idempotency-Key": `retrieval-${suffix}` },
  body: form
});
let ready = false;
for (let attempt = 0; attempt < 120; attempt++) {
  const documents = await request(`/api/v1/knowledge-bases/${kb.id}/documents`);
  if (documents.items[0]?.status === "ready") {
    ready = true;
    break;
  }
  if (documents.items[0]?.status === "failed")
    throw new Error(documents.items[0].failure_reason);
  await new Promise(resolve => setTimeout(resolve, 500));
}
if (!ready) throw new Error("检索测试文档未及时就绪");

const conversation = await request("/api/v1/conversations", {
  method: "POST",
  body: JSON.stringify({ title: `检索一致性-${suffix}` })
});
const chatResponse = await fetch(`${api}/api/v1/chat/completions`, {
  method: "POST",
  headers,
  body: JSON.stringify({
    conversation_id: conversation.id,
    question,
    kb_ids: [kb.id]
  })
});
if (!chatResponse.ok) throw new Error(`真实问答失败 ${chatResponse.status}`);
const sse = await chatResponse.text();
const metaBlock = sse
  .split("\n\n")
  .find(block => block.startsWith("event: meta"));
if (!metaBlock) throw new Error("真实问答缺少 meta");
const meta = JSON.parse(
  metaBlock
    .split("\n")
    .find(line => line.startsWith("data:"))
    .slice(5)
);
if (!sse.includes("event: citations") || !sse.includes("event: done"))
  throw new Error("真实问答未完成引用闭环");

const usageBefore = await request("/api/v1/observability/usage");
const traced = await retrieval(kb.id, question);
const low = await retrieval(kb.id, lowQuestion);
if (!traced.candidates.length || !traced.selected_count)
  throw new Error("可回答问题没有检索结果");
if (traced.candidates.length > 20 || traced.selected_count > 8)
  throw new Error("候选或 Top 8 超出上限");
if (
  traced.candidates.some(
    (item, index, items) =>
      index && items[index - 1].similarity < item.similarity
  )
) {
  throw new Error("候选未按相似度排序");
}
for (const item of traced.candidates) {
  if (
    typeof item.similarity !== "number" ||
    item.below_threshold !== item.similarity < traced.threshold
  ) {
    throw new Error("候选分数或阈值判定不完整");
  }
  if (
    item.selected !==
    traced.candidates
      .filter(value => value.selected)
      .map(value => value.chunk_id)
      .includes(item.chunk_id)
  ) {
    throw new Error("入选标记不一致");
  }
}
if (!low.candidates.some(item => item.below_threshold))
  throw new Error("低分问题未产生低于阈值候选");

const roles = await request("/api/v1/system/roles/options");
const normalRole = roles.data.find(
  item => item.roleCode === "user" || item.roleName === "普通用户"
);
const users = {};
for (const role of ["editor", "reader", "guest"]) {
  const username = `p06_${role}_${suffix.replaceAll("-", "_")}`;
  const password = "Retrieval-Test-123";
  const created = await request("/api/v1/system/users", {
    method: "POST",
    body: JSON.stringify({
      username,
      password,
      roleId: normalRole.id,
      status: 1
    })
  });
  users[role] = { id: created.data, username, password };
}
await request(`/api/v1/knowledge-bases/${kb.id}/members`, {
  method: "PUT",
  body: JSON.stringify({
    members: [
      { user_id: users.editor.id, role: "editor" },
      { user_id: users.reader.id, role: "reader" }
    ]
  })
});
const editorToken = await login(users.editor.username, users.editor.password);
const readerToken = await login(users.reader.username, users.reader.password);
const editorResult = await retrieval(kb.id, debugOnlyQuestion, editorToken);
if (!editorResult.debug) throw new Error("编辑者调试标记缺失");
const readerResponse = await fetch(
  `${api}/api/v1/knowledge-bases/${kb.id}/retrieval-test`,
  {
    method: "POST",
    headers: {
      Authorization: `Bearer ${readerToken}`,
      "Content-Type": "application/json"
    },
    body: JSON.stringify({ question: debugOnlyQuestion })
  }
);
const guestToken = await login(users.guest.username, users.guest.password);
const guestResponse = await fetch(
  `${api}/api/v1/knowledge-bases/${kb.id}/retrieval-test`,
  {
    method: "POST",
    headers: {
      Authorization: `Bearer ${guestToken}`,
      "Content-Type": "application/json"
    },
    body: JSON.stringify({ question: debugOnlyQuestion })
  }
);
const unauthenticated = await fetch(
  `${api}/api/v1/knowledge-bases/${kb.id}/retrieval-test`,
  {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question })
  }
);
if (
  readerResponse.status !== 403 ||
  guestResponse.status !== 403 ||
  unauthenticated.status !== 401
) {
  throw new Error("检索测试权限矩阵不符合要求");
}

let debugAudits = [];
for (let attempt = 0; attempt < 30; attempt++) {
  debugAudits = (await request("/api/v1/audit-logs?debug=true&page_size=100"))
    .items;
  if (
    debugAudits.some(
      item => item.action === "debug.retrieval_test" && item.object_id === kb.id
    )
  )
    break;
  await new Promise(resolve => setTimeout(resolve, 200));
}
if (
  !debugAudits.some(
    item => item.action === "debug.retrieval_test" && item.debug === true
  )
) {
  throw new Error("调试审计未正确标记");
}
const normalAudits = await request("/api/v1/audit-logs?page_size=100");
if (normalAudits.items.some(item => item.action === "debug.retrieval_test")) {
  throw new Error("默认审计列表混入调试记录");
}
const usageAfter = await request("/api/v1/observability/usage");
const regular = report =>
  report.providers.map(item => ({
    provider: item.provider,
    model: item.model,
    requests: item.requests,
    chat_input_tokens: item.chat_input_tokens,
    chat_output_tokens: item.chat_output_tokens,
    embedding_tokens: item.embedding_tokens
  }));
if (
  JSON.stringify(regular(usageBefore)) !== JSON.stringify(regular(usageAfter))
) {
  throw new Error("调试 Embedding 用量污染常规用量面板");
}
if (usageAfter.debug.operations <= usageBefore.debug.operations)
  throw new Error("调试操作未单独留档");

try {
  browser = await chromium.launch({ headless: true, args: ["--no-sandbox"] });
  const page = await browser.newPage({
    viewport: { width: 1440, height: 1000 }
  });
  const errors = [];
  page.on("pageerror", error => errors.push(error.message));
  page.on("console", message => {
    if (message.type() === "error") errors.push(message.text());
  });
  await page.goto(`${web}/#/login`);
  await page.getByPlaceholder("请输入账号").fill("admin");
  await page.getByPlaceholder("请输入密码").fill("admin123");
  await page.getByPlaceholder("请输入验证码").fill("0000");
  await page.getByRole("button", { name: "登录", exact: true }).click();
  await page.waitForURL(/welcome/);
  await page.goto(`${web}/#/knowledge/detail/${kb.id}`);
  await page.getByRole("tab", { name: "检索测试" }).click();
  await page.getByLabel("检索测试问题").fill(question);
  await page.getByRole("button", { name: "开始检索" }).click();
  await page
    .locator(".retrieval-summary")
    .getByText(`入选 ${traced.selected_count} 条`, { exact: false })
    .waitFor({ timeout: 60000 });
  await page.locator(".threshold-line").waitFor();
  await page.getByText("上下文 #1", { exact: true }).first().waitFor();
  const rows = await page
    .locator(".retrieval-test .el-table__body tbody tr")
    .count();
  if (rows !== traced.candidate_count)
    throw new Error(
      `浏览器候选数 ${rows} 与接口 ${traced.candidate_count} 不一致`
    );
  if (errors.length) throw new Error(errors.join(" | "));
  const assets = path.join(root, "docs/acceptance/assets");
  fs.mkdirSync(assets, { recursive: true });
  await page.screenshot({
    path: path.join(assets, "PRODUCT-retrieval-test.png"),
    fullPage: true
  });
} finally {
  if (browser) await browser.close();
}

const state = {
  kb_id: kb.id,
  kb_name: kbName,
  message_id: meta.message_id,
  selected_chunk_ids: traced.candidates
    .filter(item => item.selected)
    .map(item => item.chunk_id),
  candidate_count: traced.candidate_count,
  selected_count: traced.selected_count,
  threshold: traced.threshold,
  low_candidate_count: low.candidate_count,
  debug_only_question: debugOnlyQuestion,
  debug_operations_before: usageBefore.debug.operations,
  debug_operations_after: usageAfter.debug.operations,
  reader_status: readerResponse.status,
  guest_status: guestResponse.status,
  unauthenticated_status: unauthenticated.status,
  users: Object.fromEntries(
    Object.entries(users).map(([role, value]) => [role, value.id])
  )
};
fs.writeFileSync(
  path.join(tmp, "product-06-state.json"),
  JSON.stringify(state, null, 2)
);
execFileSync(
  path.join(root, "ai/.venv/bin/python"),
  [
    path.join(root, "tests/acceptance/product_06_verify.py"),
    path.join(tmp, "product-06-state.json")
  ],
  { cwd: path.join(root, "ai"), stdio: "inherit" }
);
const verification = JSON.parse(
  fs.readFileSync(path.join(tmp, "product-06-verification.json"), "utf8")
);
for (const user of Object.values(users)) {
  await request(`/api/v1/system/users/${user.id}`, { method: "DELETE" });
}
await request(`/api/v1/knowledge-bases/${kb.id}`, { method: "DELETE" });
const evidence = {
  passed: true,
  ...verification,
  candidate_count: state.candidate_count,
  selected_count: state.selected_count,
  threshold: state.threshold,
  low_candidate_count: state.low_candidate_count,
  debug_operations_before: state.debug_operations_before,
  debug_operations_after: state.debug_operations_after,
  reader_status: state.reader_status,
  guest_status: state.guest_status,
  unauthenticated_status: state.unauthenticated_status
};
fs.writeFileSync(
  path.join(root, "docs/acceptance/PRODUCT-retrieval-test.json"),
  JSON.stringify(evidence, null, 2)
);
console.log(
  "PASS real retrieval trace, permissions, debug audit/usage and Chromium visualization",
  evidence
);

<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from "vue";
import { useMediaQuery } from "@vueuse/core";
import { ElMessage } from "element-plus";
import { listKnowledgeBases } from "@/api/knowledge";
import type { KnowledgeBase } from "@/api/knowledge";
import {
  createConversation,
  getCitation,
  getMessages,
  listConversations,
  putMessageFeedback,
  exportConversation,
  streamChat
} from "@/api/chat";
import type {
  ChatMessage,
  CitationDetail,
  CitationItem,
  Conversation
} from "@/api/chat";
import { conversationTitle, splitCitationText } from "@/utils/pdlChat";
import CitationContent from "./components/CitationContent.vue";
import PdlDocumentOriginal from "@/components/PdlDocumentOriginal/index.vue";
import { copyText, downloadConversationMarkdown } from "@/utils/pdlExport";

defineOptions({ name: "ChatWorkbench" });
const kbs = ref<KnowledgeBase[]>([]);
const selectedKBs = ref<string[]>([]);
const conversations = ref<Conversation[]>([]);
const current = ref("");
const messages = ref<ChatMessage[]>([]);
const question = ref("");
const generating = ref(false);
const loading = ref(true);
const error = ref("");
const requestID = ref("");
const citations = ref<CitationItem[]>([]);
const drawer = ref(false);
const conversationDrawer = ref(false);
const citation = ref<CitationDetail>();
const originalVisible = ref(false);
const originalDocumentID = ref("");
const originalVersion = ref<number>();
const citationLoading = ref(false);
const citationError = ref("");
const activeCitation = ref<CitationItem>();
const lastQuestion = ref("");
const feedbackValues = ref<Record<string, string>>({});
const feedbackSaving = ref("");
const copyingMessage = ref("");
const exporting = ref(false);
const messageContainer = ref<HTMLElement>();
const isWide = useMediaQuery("(min-width: 1440px)");
const isMobile = useMediaQuery("(max-width: 767px)");
const citationDrawerSize = computed(() => (isMobile.value ? "92%" : "420px"));
const examples = ["年假多少天", "项目交付边界是什么", "班车几点发车"];
let controller: AbortController | null = null;
let citationSequence = 0;
let citationTrigger: HTMLElement | null = null;

const currentTitle = computed(() => {
  const saved = conversations.value.find(
    item => item.id === current.value
  )?.title;
  if (saved && saved !== "新会话") return saved;
  const firstQuestion = messages.value.find(
    item => item.role === "user"
  )?.content;
  return firstQuestion ? conversationTitle(firstQuestion) : "新会话";
});
const selectedKBNames = computed(() =>
  kbs.value
    .filter(item => selectedKBs.value.includes(item.id))
    .map(item => item.name)
    .join("、")
);
const waitingForToken = computed(() => {
  const assistant = messages.value[messages.value.length - 1];
  return (
    generating.value && assistant?.role === "assistant" && !assistant.content
  );
});

async function load() {
  loading.value = true;
  error.value = "";
  try {
    const [kbResult, conversationResult] = await Promise.all([
      listKnowledgeBases({ page: 1, page_size: 100 }),
      listConversations()
    ]);
    kbs.value = kbResult.items;
    conversations.value = conversationResult.items;
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "问答工作台加载失败";
  } finally {
    loading.value = false;
  }
}
function resetResult() {
  error.value = "";
  requestID.value = "";
  citations.value = [];
  citation.value = undefined;
  activeCitation.value = undefined;
  drawer.value = false;
}
function newConversation() {
  if (generating.value) return;
  current.value = "";
  messages.value = [];
  question.value = "";
  conversationDrawer.value = false;
  resetResult();
}
async function openConversation(id: string) {
  if (generating.value) return;
  current.value = id;
  conversationDrawer.value = false;
  resetResult();
  try {
    const [messageResult, exportResult] = await Promise.all([
      getMessages(id),
      exportConversation(id)
    ]);
    messages.value = messageResult.items;
    const latestAuthorization = [...messageResult.items]
      .reverse()
      .find(item => item.authorized_kb_ids?.length);
    selectedKBs.value = (latestAuthorization?.authorized_kb_ids || []).filter(
      id => kbs.value.some(kb => kb.id === id)
    );
    const latestAssistant = [...exportResult.messages]
      .reverse()
      .find(item => item.role === "assistant" && item.citations.length);
    citations.value = (latestAssistant?.citations || []).map(item => ({
      id: item.id,
      chunk_id: "",
      ordinal: item.ordinal,
      snippet: item.snippet
    }));
    await scrollToLatest();
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "会话加载失败";
  }
}
async function scrollToLatest() {
  await nextTick();
  messageContainer.value?.scrollTo({
    top: messageContainer.value.scrollHeight,
    behavior: "instant"
  });
}
async function send(isRetry = false) {
  const text = question.value.trim();
  if (!text || !selectedKBs.value.length || generating.value) return;
  generating.value = true;
  error.value = "";
  requestID.value = "";
  citations.value = [];
  lastQuestion.value = text;
  controller = new AbortController();
  try {
    if (!current.value) {
      const created = await createConversation(conversationTitle(text));
      current.value = created.id;
      conversations.value.unshift(created);
    }
    const replacing =
      isRetry &&
      messages.value[messages.value.length - 1]?.role === "assistant";
    if (replacing) messages.value.pop();
    else messages.value.push({ role: "user", content: text });
    const assistant: ChatMessage = { role: "assistant", content: "" };
    messages.value.push(assistant);
    question.value = "";
    await scrollToLatest();
    await streamChat(
      {
        conversation_id: current.value,
        question: text,
        kb_ids: selectedKBs.value
      },
      {
        meta: data => {
          assistant.id = data.message_id;
        },
        token: data => {
          assistant.content += data.text;
        },
        citations: data => {
          citations.value = data.items;
        },
        done: data => {
          assistant.outcome = data.outcome;
          if (data.outcome === "no_evidence")
            assistant.content = data.content || "现有资料不足以回答该问题。";
        },
        error: data => {
          error.value = data.message || "暂时无法生成回答，请重试";
          requestID.value = data.request_id ?? "";
          assistant.outcome = "failed";
        }
      },
      controller.signal
    );
  } catch (cause) {
    const assistant = messages.value[messages.value.length - 1];
    if ((cause as Error).name === "AbortError") {
      if (assistant?.role === "assistant") assistant.outcome = "cancelled";
    } else {
      error.value = cause instanceof Error ? cause.message : "问答失败，请重试";
      requestID.value =
        (cause as Error & { requestId?: string }).requestId ?? "";
      if (assistant?.role === "assistant") assistant.outcome = "failed";
    }
  } finally {
    generating.value = false;
    controller = null;
    await scrollToLatest();
  }
}
function stop() {
  controller?.abort();
}
function retry() {
  question.value = lastQuestion.value;
  send(true);
}
function askExample(text: string) {
  if (!selectedKBs.value.length && kbs.value.length)
    selectedKBs.value = [kbs.value[0].id];
  question.value = text;
  send();
}
function citationFor(ordinal?: number) {
  return citations.value.find(item => item.ordinal === ordinal);
}
function openCitationOrdinal(ordinal: number, event: Event) {
  const item = citationFor(ordinal);
  if (item) openCitation(item, event);
}
async function loadCitation() {
  const item = activeCitation.value;
  if (!item) return;
  const sequence = ++citationSequence;
  citationLoading.value = true;
  citationError.value = "";
  citation.value = undefined;
  try {
    const result = await getCitation(item.id);
    if (sequence === citationSequence) citation.value = result;
  } catch (cause) {
    if (sequence === citationSequence)
      citationError.value =
        cause instanceof Error ? cause.message : "引用加载失败，请重试";
  } finally {
    if (sequence === citationSequence) citationLoading.value = false;
  }
}
function openCitation(item: CitationItem, event: Event) {
  citationTrigger = event.currentTarget as HTMLElement;
  activeCitation.value = item;
  drawer.value = true;
  loadCitation();
}
function closeCitation() {
  drawer.value = false;
  citationSequence += 1;
  nextTick(() => citationTrigger?.focus());
}
function openOriginalDocument(target: {
  documentId: string;
  version?: number;
}) {
  originalDocumentID.value = target.documentId;
  originalVersion.value = target.version;
  originalVisible.value = true;
}
async function copyRequestID() {
  if (!requestID.value) return;
  try {
    await navigator.clipboard.writeText(requestID.value);
    ElMessage.success("请求 ID 已复制");
  } catch {
    ElMessage.error("复制失败，请手动复制请求 ID");
  }
}
async function copyAnswer(message: ChatMessage) {
  if (!message.id || copyingMessage.value) return;
  copyingMessage.value = message.id;
  try {
    await copyText(message.content);
    ElMessage.success("回答已复制");
  } catch (cause) {
    ElMessage.error(
      cause instanceof Error ? cause.message : "复制失败，请手动选择回答"
    );
  } finally {
    copyingMessage.value = "";
  }
}
async function exportCurrent() {
  if (!current.value || !messages.value.length || exporting.value) return;
  exporting.value = true;
  try {
    const data = await exportConversation(current.value);
    const filename = downloadConversationMarkdown(data);
    ElMessage.success(`会话已导出为 ${filename}`);
  } catch (cause) {
    ElMessage.error(cause instanceof Error ? cause.message : "会话导出失败");
  } finally {
    exporting.value = false;
  }
}
async function submitFeedback(
  message: ChatMessage,
  value: "helpful" | "not_helpful"
) {
  if (!message.id || feedbackSaving.value) return;
  feedbackSaving.value = message.id;
  try {
    await putMessageFeedback(message.id, value);
    feedbackValues.value[message.id] = value;
    ElMessage.success("反馈已保存");
  } catch (cause) {
    ElMessage.error(cause instanceof Error ? cause.message : "反馈保存失败");
  } finally {
    feedbackSaving.value = "";
  }
}
onMounted(load);
onBeforeUnmount(() => {
  controller?.abort();
  citationSequence += 1;
});
</script>

<template>
  <div class="pdl-page-chat">
    <aside class="pdl-chat-sidebar" aria-label="会话列表">
      <div class="pdl-chat-sidebar-header">
        <h1>会话</h1>
        <el-button :disabled="generating" @click="newConversation">
          新会话
        </el-button>
      </div>
      <div class="pdl-conversation-list">
        <button
          v-for="item in conversations"
          :key="item.id"
          type="button"
          class="pdl-conversation-item"
          :class="{ 'is-current': current === item.id }"
          @click="openConversation(item.id)"
        >
          {{ item.title || "新会话" }}
        </button>
        <p v-if="!loading && !conversations.length" class="pdl-sidebar-empty">
          暂无历史会话
        </p>
      </div>
    </aside>

    <main class="pdl-chat-main">
      <div class="pdl-chat-mobile-bar">
        <el-button aria-label="打开会话列表" @click="conversationDrawer = true">
          会话
        </el-button>
        <span>{{ selectedKBNames || "选择知识库" }}</span>
        <el-button
          v-if="current && messages.length"
          link
          aria-label="导出会话"
          :disabled="generating || exporting"
          @click="exportCurrent"
        >
          导出
        </el-button>
      </div>
      <header class="pdl-chat-header">
        <div class="pdl-chat-title-row">
          <div>
            <h2>{{ currentTitle }}</h2>
            <p>回答仅基于你有权访问的知识库</p>
          </div>
          <el-button
            v-if="current && messages.length"
            :loading="exporting"
            :disabled="generating"
            @click="exportCurrent"
          >
            导出 Markdown
          </el-button>
        </div>
        <el-select
          v-model="selectedKBs"
          multiple
          collapse-tags
          :collapse-tags-tooltip="true"
          :max-collapse-tags="2"
          placeholder="选择授权知识库"
          aria-label="选择授权知识库"
          :disabled="generating"
        >
          <el-option
            v-for="kb in kbs"
            :key="kb.id"
            :label="kb.name"
            :value="kb.id"
          />
        </el-select>
      </header>

      <section
        ref="messageContainer"
        class="pdl-chat-messages"
        aria-label="对话内容"
      >
        <div v-if="loading" class="pdl-chat-loading">
          <el-skeleton :rows="4" animated />
        </div>
        <div v-else-if="!messages.length" class="pdl-chat-empty">
          <h2>选择知识库，然后开始提问</h2>
          <p>每个回答都可以打开来源，核对授权文档中的原文。</p>
          <div v-if="kbs.length" class="pdl-example-questions">
            <button
              v-for="example in examples"
              :key="example"
              type="button"
              @click="askExample(example)"
            >
              {{ example }}
            </button>
          </div>
          <p v-else class="pdl-chat-no-kb">
            你还不是任何知识库的成员，请联系知识库管理员添加权限。
          </p>
        </div>
        <div v-else class="pdl-message-list">
          <article
            v-for="(message, index) in messages"
            :key="message.id || index"
            class="pdl-message"
            :class="message.role === 'user' ? 'is-user' : 'is-assistant'"
          >
            <div class="pdl-message-author">
              {{ message.role === "user" ? "你" : "助手" }}
            </div>
            <div v-if="message.role === 'user'" class="pdl-user-bubble">
              {{ message.content }}
            </div>
            <div v-else class="pdl-assistant-content">
              <template
                v-for="(part, partIndex) in splitCitationText(message.content)"
                :key="partIndex"
              >
                <el-button
                  v-if="part.ordinal !== undefined && citationFor(part.ordinal)"
                  link
                  class="pdl-inline-citation"
                  :aria-label="`查看来源 ${part.ordinal}`"
                  @click="openCitationOrdinal(part.ordinal, $event)"
                >
                  [{{ part.ordinal }}]
                </el-button>
                <span v-else>{{ part.text }}</span>
              </template>
              <span
                v-if="waitingForToken && index === messages.length - 1"
                class="pdl-generation-status"
                role="status"
              >
                正在检索授权资料…
              </span>
              <span
                v-else-if="generating && index === messages.length - 1"
                class="pdl-generation-cursor"
                aria-hidden="true"
              >
                ▍
              </span>
              <p
                v-if="message.outcome === 'cancelled'"
                class="pdl-message-outcome"
              >
                已停止生成。
                <el-button link @click="retry">重新生成</el-button>
              </p>
              <div
                v-if="
                  message.id &&
                  ['answered', 'no_evidence'].includes(message.outcome || '')
                "
                class="pdl-message-feedback"
              >
                <el-button
                  link
                  :disabled="copyingMessage === message.id"
                  @click="copyAnswer(message)"
                >
                  {{ copyingMessage === message.id ? "正在复制" : "复制回答" }}
                </el-button>
                <span>这条回答有帮助吗？</span>
                <el-button
                  link
                  :type="
                    feedbackValues[message.id] === 'helpful'
                      ? 'primary'
                      : 'default'
                  "
                  :disabled="feedbackSaving === message.id"
                  @click="submitFeedback(message, 'helpful')"
                  >有用</el-button
                >
                <el-button
                  link
                  :type="
                    feedbackValues[message.id] === 'not_helpful'
                      ? 'primary'
                      : 'default'
                  "
                  :disabled="feedbackSaving === message.id"
                  @click="submitFeedback(message, 'not_helpful')"
                  >无用</el-button
                >
              </div>
            </div>
          </article>
        </div>

        <section
          v-if="citations.length"
          class="pdl-sources"
          aria-label="回答来源"
        >
          <h3>来源</h3>
          <div v-for="item in citations" :key="item.id" class="pdl-source-item">
            <el-button link @click="openCitation(item, $event)">
              [{{ item.ordinal }}] 查看来源
            </el-button>
            <p>{{ item.snippet }}</p>
          </div>
        </section>
      </section>

      <div class="pdl-chat-composer">
        <el-alert v-if="error" type="error" :title="error" :closable="false">
          <div class="pdl-chat-error-detail">
            <span v-if="requestID" class="pdl-request-id">
              请求 ID：{{ requestID }}
              <el-button link @click="copyRequestID">复制</el-button>
            </span>
            <el-button v-if="lastQuestion && !generating" @click="retry">
              重试
            </el-button>
          </div>
        </el-alert>
        <div class="pdl-chat-input-row">
          <el-input
            v-model="question"
            type="textarea"
            :autosize="{ minRows: 3, maxRows: 6 }"
            placeholder="输入你的问题"
            @keyup.ctrl.enter="send()"
          />
          <el-button
            v-if="!generating"
            type="primary"
            :disabled="!selectedKBs.length || !question.trim()"
            @click="send()"
          >
            发送
          </el-button>
          <el-button v-else type="danger" @click="stop">停止生成</el-button>
        </div>
        <p>
          {{
            isMobile
              ? "回答仅基于你有权访问的知识库"
              : "Ctrl+Enter 发送 · 回答仅基于你有权访问的知识库"
          }}
        </p>
      </div>
    </main>

    <aside
      v-if="drawer && isWide"
      class="pdl-citation-panel"
      aria-label="原文引用"
    >
      <header>
        <h2>原文引用</h2>
        <el-button aria-label="关闭引用" link @click="closeCitation"
          >关闭</el-button
        >
      </header>
      <CitationContent
        :citation="citation"
        :loading="citationLoading"
        :error="citationError"
        @retry="loadCitation"
        @original="openOriginalDocument"
      />
    </aside>
    <el-drawer
      v-if="!isWide"
      v-model="drawer"
      title="原文引用"
      :size="citationDrawerSize"
      :show-close="false"
      class="pdl-citation-drawer"
    >
      <template #header>
        <div class="pdl-citation-drawer-header">
          <span>原文引用</span>
          <el-button aria-label="关闭引用" link @click="closeCitation">
            关闭
          </el-button>
        </div>
      </template>
      <CitationContent
        :citation="citation"
        :loading="citationLoading"
        :error="citationError"
        @retry="loadCitation"
        @original="openOriginalDocument"
      />
    </el-drawer>
    <el-drawer
      v-model="conversationDrawer"
      title="会话"
      direction="ltr"
      size="86%"
      class="pdl-conversation-drawer"
    >
      <el-button class="w-full" @click="newConversation"> 新会话 </el-button>
      <div class="pdl-conversation-list mt-4">
        <button
          v-for="item in conversations"
          :key="item.id"
          type="button"
          class="pdl-conversation-item"
          :class="{ 'is-current': current === item.id }"
          @click="openConversation(item.id)"
        >
          {{ item.title || "新会话" }}
        </button>
        <p v-if="!conversations.length" class="pdl-sidebar-empty">
          暂无历史会话
        </p>
      </div>
    </el-drawer>
    <PdlDocumentOriginal
      v-model="originalVisible"
      :document-id="originalDocumentID"
      :version="originalVersion"
      :filename="citation?.filename"
    />
  </div>
</template>

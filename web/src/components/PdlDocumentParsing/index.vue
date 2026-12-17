<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { getDocumentParsing } from "@/api/knowledge";
import type { DocumentParsingResult } from "@/api/knowledge";
import { documentStatusLabels, labelOf } from "@/utils/pdlDisplay";

const props = defineProps<{
  modelValue: boolean;
  documentId: string;
}>();
const emit = defineEmits<{ "update:modelValue": [value: boolean] }>();
const visible = computed({
  get: () => props.modelValue,
  set: value => emit("update:modelValue", value)
});
const result = ref<DocumentParsingResult>();
const selectedVersion = ref<number>();
const activeSection = ref("text");
const loading = ref(false);
const error = ref("");
let sequence = 0;

function statusLabel(status: string) {
  return labelOf(documentStatusLabels, status);
}
function release() {
  result.value = undefined;
  selectedVersion.value = undefined;
  error.value = "";
}
async function load() {
  if (!props.documentId) return;
  const current = ++sequence;
  loading.value = true;
  error.value = "";
  try {
    const response = await getDocumentParsing(
      props.documentId,
      selectedVersion.value
    );
    if (current !== sequence) return;
    result.value = response;
    selectedVersion.value = response.version;
  } catch (cause) {
    if (current === sequence) {
      result.value = undefined;
      error.value =
        cause instanceof Error ? cause.message : "解析预览读取失败，请重试";
    }
  } finally {
    if (current === sequence) loading.value = false;
  }
}
watch(
  () => [props.modelValue, props.documentId] as const,
  ([open]) => {
    if (open) {
      release();
      activeSection.value = "text";
      load();
    } else {
      sequence++;
      release();
    }
  },
  { immediate: true }
);
onBeforeUnmount(() => sequence++);
</script>

<template>
  <el-dialog
    v-model="visible"
    :title="`解析预览 · ${result?.filename || '文档'}`"
    width="90%"
    top="4vh"
    class="pdl-parsing-dialog"
    @closed="release"
  >
    <div v-if="result" class="parsing-toolbar">
      <el-select
        v-model="selectedVersion"
        aria-label="解析版本"
        :disabled="loading"
        @change="load"
      >
        <el-option
          v-for="item in result.versions"
          :key="item.version"
          :value="item.version"
          :label="`版本 ${item.version} · ${statusLabel(item.status)}${item.version === result.current_version ? ' · 当前' : ''}`"
        />
      </el-select>
      <span>{{ result.parser }} · {{ result.chunker_version }}</span>
    </div>
    <el-skeleton v-if="loading" :rows="10" animated />
    <template v-else-if="error">
      <el-alert type="error" :title="error" :closable="false" />
      <el-button class="mt-4" @click="load">重新加载</el-button>
    </template>
    <template v-else-if="result">
      <el-alert
        v-if="result.failure_reason"
        type="error"
        :title="`版本 ${result.version} 处理失败：${result.failure_reason}`"
        :closable="false"
        class="parsing-failure"
      />
      <el-alert
        v-else-if="result.status !== 'ready'"
        type="info"
        :title="`版本 ${result.version} 当前状态为${statusLabel(result.status)}，完成后可查看解析结果。`"
        :closable="false"
        class="parsing-failure"
      />
      <el-tabs v-model="activeSection" class="parsing-sections">
        <el-tab-pane label="解析纯文本" name="text">
          <pre
            v-if="result.parsed_text !== null"
            class="parsing-text"
            data-testid="parsed-text"
            >{{ result.parsed_text }}</pre
          >
          <el-empty v-else description="此版本没有可预览的解析文本" />
        </el-tab-pane>
        <el-tab-pane
          :label="`分块结果（${result.chunks.length}）`"
          name="chunks"
        >
          <div v-if="result.chunks.length" class="parsing-chunks">
            <article
              v-for="chunk in result.chunks"
              :key="chunk.chunk_index"
              class="parsing-chunk"
              :data-chunk-index="chunk.chunk_index"
            >
              <header>
                <strong>分块 {{ chunk.chunk_index + 1 }}</strong>
                <span
                  >{{ chunk.token_count }} Tokens ·
                  {{ chunk.character_count }} 字符</span
                >
              </header>
              <div class="parsing-heading">
                {{ chunk.heading_path.join(" / ") || "未分章节" }}
              </div>
              <pre class="parsing-chunk-content">{{ chunk.content }}</pre>
            </article>
          </div>
          <el-empty v-else description="此版本没有可预览的分块" />
        </el-tab-pane>
      </el-tabs>
    </template>
    <template #footer>
      <el-button @click="visible = false">关闭</el-button>
    </template>
  </el-dialog>
</template>

<style scoped>
.parsing-toolbar {
  display: flex;
  gap: 16px;
  align-items: center;
  margin-bottom: 16px;
  color: var(--pdl-text-secondary);
}

.parsing-toolbar .el-select {
  width: 300px;
}

.parsing-failure {
  margin-bottom: 16px;
}

.parsing-text,
.parsing-chunk-content {
  padding: 16px;
  margin: 0;
  overflow: auto;
  font: 14px/24px var(--pdl-font-sans);
  color: var(--pdl-text);
  overflow-wrap: anywhere;
  white-space: pre-wrap;
  background: var(--pdl-bg-page);
  border: 1px solid var(--pdl-border);
  border-radius: 6px;
}

.parsing-text {
  max-height: 62vh;
}

.parsing-chunks {
  max-height: 62vh;
  overflow: auto;
}

.parsing-chunk {
  padding: 16px;
  margin-bottom: 16px;
  border: 1px solid var(--pdl-border);
  border-radius: 6px;
}

.parsing-chunk header {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  justify-content: space-between;
  margin-bottom: 8px;
}

.parsing-chunk header span,
.parsing-heading {
  font-size: 13px;
  color: var(--pdl-text-secondary);
}

.parsing-heading {
  margin-bottom: 12px;
}

.parsing-chunk-content {
  max-height: 300px;
}
</style>

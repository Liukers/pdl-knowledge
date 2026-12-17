<template>
  <el-dialog
    v-model="visible"
    :title="filename || '原文预览'"
    width="80%"
    top="5vh"
    class="pdl-original-dialog"
    @closed="release"
  >
    <el-skeleton v-if="loading" :rows="10" animated />
    <template v-else-if="error">
      <el-alert type="error" :title="error" :closable="false" />
      <el-button class="mt-4" @click="load">重新加载</el-button>
    </template>
    <pre v-else-if="textContent" class="pdl-original-text">{{
      textContent
    }}</pre>
    <iframe
      v-else-if="pdfURL"
      :src="pdfURL"
      class="pdl-original-frame"
      :title="`${filename || '文档'} 原文预览`"
    />
    <p v-else class="pdl-original-download-hint">
      此格式暂不支持在线预览，请下载后使用本地文档软件打开。
    </p>
    <template #footer>
      <el-button @click="visible = false">关闭</el-button>
      <el-button
        type="primary"
        :disabled="!content"
        :loading="loading"
        @click="download"
      >
        下载原文
      </el-button>
    </template>
  </el-dialog>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { getDocumentOriginal } from "@/api/knowledge";

const props = defineProps<{
  modelValue: boolean;
  documentId: string;
  version?: number;
  filename?: string;
}>();
const emit = defineEmits<{ "update:modelValue": [value: boolean] }>();
const visible = computed({
  get: () => props.modelValue,
  set: value => emit("update:modelValue", value)
});
const loading = ref(false);
const error = ref("");
const content = ref<Blob>();
const textContent = ref("");
const pdfURL = ref("");
let sequence = 0;

function release() {
  if (pdfURL.value) URL.revokeObjectURL(pdfURL.value);
  pdfURL.value = "";
  content.value = undefined;
  textContent.value = "";
}
async function load() {
  if (!props.documentId) return;
  const current = ++sequence;
  release();
  loading.value = true;
  error.value = "";
  try {
    const blob = await getDocumentOriginal(
      props.documentId,
      false,
      props.version
    );
    if (current !== sequence) return;
    content.value = blob;
    if (["text/plain", "text/markdown"].includes(blob.type)) {
      textContent.value = await blob.text();
    } else if (blob.type === "application/pdf") {
      pdfURL.value = URL.createObjectURL(blob);
    }
  } catch (cause) {
    if (current === sequence) {
      error.value = cause instanceof Error ? cause.message : "原文读取失败";
    }
  } finally {
    if (current === sequence) loading.value = false;
  }
}
function download() {
  if (!content.value) return;
  const url = URL.createObjectURL(content.value);
  const link = document.createElement("a");
  link.href = url;
  link.download = props.filename || "document";
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
watch(
  () => [props.modelValue, props.documentId, props.version] as const,
  ([open]) => {
    if (open) load();
    else sequence++;
  }
);
onBeforeUnmount(() => {
  sequence++;
  release();
});
</script>

<style scoped>
.pdl-original-text {
  max-height: 65vh;
  padding: 20px;
  margin: 0;
  overflow: auto;
  font: 14px/26px var(--pdl-font-sans);
  color: var(--pdl-text);
  overflow-wrap: anywhere;
  white-space: pre-wrap;
  background: var(--pdl-bg-page);
  border: 1px solid var(--pdl-border);
  border-radius: 6px;
}

.pdl-original-frame {
  width: 100%;
  height: 65vh;
  background: var(--pdl-bg-page);
  border: 1px solid var(--pdl-border);
  border-radius: 6px;
}

.pdl-original-download-hint {
  margin: 0;
  line-height: 24px;
  color: var(--pdl-text-secondary);
}
</style>

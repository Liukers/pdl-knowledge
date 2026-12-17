<template>
  <section class="usage-panel">
    <div class="usage-toolbar">
      <p>统计 {{ report?.month || "当前月" }} 的真实调用与全量存储。</p>
      <el-button :loading="loading" @click="load">刷新</el-button>
    </div>
    <el-alert
      v-if="error"
      type="error"
      :title="error"
      :closable="false"
      class="mb-4"
    />
    <template v-if="report">
      <div class="usage-stats">
        <div class="usage-stat">
          <span>文档总数</span>
          <strong>{{ number(report.documents.total) }}</strong>
          <small>{{ statusSummary }}</small>
        </div>
        <div class="usage-stat">
          <span>原件逻辑存储</span>
          <strong>{{ bytes(report.storage.original_bytes) }}</strong>
          <small>{{ report.storage.document_versions }} 个文档版本</small>
        </div>
        <div class="usage-stat">
          <span>PostgreSQL 实际大小</span>
          <strong>{{ bytes(report.storage.postgres_bytes) }}</strong>
          <small>数据库当前物理占用</small>
        </div>
        <div class="usage-stat">
          <span>AI 服务磁盘可用</span>
          <strong>{{ bytes(report.storage.disk.free_bytes) }}</strong>
          <small>已用 {{ bytes(report.storage.disk.used_bytes) }}</small>
        </div>
      </div>
      <el-alert
        v-if="hasMissingUsage"
        type="warning"
        title="部分历史记录未保存完整用量；表格中的“部分缺失”表示不能视为精确总量。"
        :closable="false"
        class="mt-4 mb-4"
      />
      <el-table :data="report.providers" empty-text="本月尚无用量记录">
        <el-table-column prop="provider" label="Provider" min-width="150" />
        <el-table-column prop="model" label="模型" min-width="180" />
        <el-table-column
          label="请求/任务"
          width="110"
          align="right"
          header-align="right"
        >
          <template #default="{ row }">{{ number(row.requests) }}</template>
        </el-table-column>
        <el-table-column
          label="Chat 输入 Token"
          min-width="150"
          align="right"
          header-align="right"
        >
          <template #default="{ row }">{{
            number(row.chat_input_tokens)
          }}</template>
        </el-table-column>
        <el-table-column
          label="Chat 输出 Token"
          min-width="150"
          align="right"
          header-align="right"
        >
          <template #default="{ row }">{{
            number(row.chat_output_tokens)
          }}</template>
        </el-table-column>
        <el-table-column
          label="Embedding Token"
          min-width="150"
          align="right"
          header-align="right"
        >
          <template #default="{ row }">{{
            number(row.embedding_tokens)
          }}</template>
        </el-table-column>
        <el-table-column label="用量完整性" width="130">
          <template #default="{ row }">
            <PdlStatus
              :label="row.complete ? '完整' : '部分缺失'"
              :tone="row.complete ? 'success' : 'warning'"
            />
          </template>
        </el-table-column>
      </el-table>
      <p class="usage-note">
        Token 包含直接问答、评测和摄取记录；逻辑原件大小、PostgreSQL
        实际大小和机器磁盘占用是不同口径，不应相加。本页面不估算费用。
      </p>
      <p v-if="report.debug.operations" class="usage-note">
        另有 {{ report.debug.operations }} 次调试操作，单独记录 Embedding Token
        {{ number(report.debug.embedding_tokens) }}，未计入上方常规用量；{{
          report.debug.complete ? "调试用量完整。" : "部分调试用量字段缺失。"
        }}
      </p>
    </template>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { getUsageReport } from "@/api/evaluation";
import type { UsageReport } from "@/api/evaluation";
import { formatBytes } from "@/utils/pdlDisplay";
import PdlStatus from "@/components/PdlStatus/index.vue";

const report = ref<UsageReport>();
const loading = ref(false);
const error = ref("");
const number = (value: number) => new Intl.NumberFormat("zh-CN").format(value);
const bytes = (value: number) => formatBytes(value);
const statusSummary = computed(() => {
  const statuses = report.value?.documents.by_status || {};
  return `可用 ${statuses.ready || 0} · 处理中 ${statuses.queued || 0} · 失败 ${statuses.failed || 0}`;
});
const hasMissingUsage = computed(
  () =>
    Boolean(report.value?.providers.some(item => !item.complete)) ||
    Boolean(report.value?.storage.missing_document_sizes)
);
async function load() {
  loading.value = true;
  error.value = "";
  try {
    report.value = await getUsageReport();
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "用量报告加载失败";
  } finally {
    loading.value = false;
  }
}
onMounted(load);
</script>

<style scoped>
.usage-toolbar {
  display: flex;
  gap: 16px;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 20px;
}

.usage-toolbar p {
  margin: 0;
  font-size: 13px;
  color: var(--pdl-text-secondary);
}

.usage-stats {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 16px;
}

.usage-stat {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
  padding: 20px;
  background: var(--pdl-bg-page);
  border: 1px solid var(--pdl-border);
  border-radius: 8px;
}

.usage-stat span,
.usage-stat small {
  font-size: 12px;
  line-height: 18px;
  color: var(--pdl-text-secondary);
}

.usage-stat strong {
  font-size: 24px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.usage-note {
  margin: 20px 0 0;
  font-size: 12px;
  line-height: 20px;
  color: var(--pdl-text-secondary);
}

@media (width <= 1100px) {
  .usage-stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>

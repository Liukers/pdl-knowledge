<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from "vue";
import { ElMessage } from "element-plus";
import { listDocuments, listKnowledgeBases } from "@/api/knowledge";
import type { DocumentInfo, KnowledgeBase } from "@/api/knowledge";
import {
  createEvaluation,
  exportEvaluation,
  exportEvaluationMarkdown,
  getEvaluation,
  importEvaluationDataset,
  listAuditLogs,
  listEvaluationDatasets,
  listEvaluations,
  listMessageMetrics
} from "@/api/evaluation";
import type {
  AuditLog,
  EvaluationDataset,
  EvaluationRun,
  MessageMetric
} from "@/api/evaluation";
import {
  documentStatusLabels,
  evaluationStatusLabels,
  labelOf
} from "@/utils/pdlDisplay";
import PdlStatus from "@/components/PdlStatus/index.vue";
import FeedbackClosure from "./feedback.vue";
import UsagePanel from "./usage.vue";

defineOptions({ name: "EvaluationCenter" });
const activeTab = ref("runs");
const datasets = ref<EvaluationDataset[]>([]);
const runs = ref<EvaluationRun[]>([]);
const kbs = ref<KnowledgeBase[]>([]);
const documents = ref<DocumentInfo[]>([]);
const importKB = ref("");
const importDocument = ref("");
const importVersion = ref("v1");
const goldenFile = ref<File>();
const goldenText = ref("");
const selectedDataset = ref("");
const loading = ref(false);
const importing = ref(false);
const creating = ref(false);
const error = ref("");
const detailVisible = ref(false);
const detail = ref<EvaluationRun>();
const audits = ref<AuditLog[]>([]);
const metrics = ref<MessageMetric[]>([]);
const auditRequestID = ref("");
const auditAction = ref("");
const auditResult = ref("");
const auditDebug = ref("");
const metricRequestID = ref("");
const metricOutcome = ref("");
let timer: number | undefined;

const selectedDatasetInfo = computed(() =>
  datasets.value.find(item => item.id === selectedDataset.value)
);
const canImport = computed(
  () =>
    importKB.value &&
    importDocument.value &&
    importVersion.value.trim() &&
    goldenText.value
);

function percent(value?: number) {
  return value === null || value === undefined
    ? "—"
    : `${(value * 100).toFixed(1)}%`;
}
function statusTone(
  value?: string
): "success" | "info" | "warning" | "danger" | "neutral" {
  if (["done", "answered", "success"].includes(value || "")) return "success";
  if (value === "running") return "info";
  if (value === "forbidden") return "warning";
  if (value === "failed") return "danger";
  return "neutral";
}
function time(value?: string) {
  return value ? new Date(value).toLocaleString("zh-CN") : "—";
}
function clearTimer() {
  if (timer !== undefined) window.clearTimeout(timer);
  timer = undefined;
}
function schedulePolling() {
  clearTimer();
  if (!runs.value.some(item => ["queued", "running"].includes(item.status)))
    return;
  timer = window.setTimeout(async () => {
    await loadRuns();
    schedulePolling();
  }, 3000);
}
async function loadRuns() {
  runs.value = (await listEvaluations()).items;
}
async function loadDatasets() {
  datasets.value = (await listEvaluationDatasets()).items;
  if (!selectedDataset.value && datasets.value.length)
    selectedDataset.value = datasets.value[0].id;
}
async function load() {
  loading.value = true;
  error.value = "";
  try {
    const [kbResult] = await Promise.all([
      listKnowledgeBases({ page: 1, page_size: 100 }),
      loadDatasets(),
      loadRuns()
    ]);
    kbs.value = kbResult.items;
    schedulePolling();
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "评测中心加载失败";
  } finally {
    loading.value = false;
  }
}
async function readGolden(event: Event) {
  const input = event.target as HTMLInputElement;
  goldenFile.value = input.files?.[0];
  goldenText.value = goldenFile.value ? await goldenFile.value.text() : "";
}
async function importDataset() {
  if (!canImport.value || importing.value) return;
  importing.value = true;
  error.value = "";
  try {
    const cases = JSON.parse(goldenText.value);
    if (!Array.isArray(cases)) throw new Error("金标准 JSON 顶层必须是数组");
    const created = await importEvaluationDataset({
      kb_id: importKB.value,
      document_id: importDocument.value,
      version: importVersion.value.trim(),
      cases
    });
    selectedDataset.value = created.id;
    ElMessage.success("金标准数据集已导入");
    await loadDatasets();
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "数据集导入失败";
  } finally {
    importing.value = false;
  }
}
async function startRun() {
  if (!selectedDataset.value || creating.value) return;
  creating.value = true;
  error.value = "";
  try {
    await createEvaluation(selectedDataset.value);
    ElMessage.success("评测已创建，Worker 将按顺序执行");
    await loadRuns();
    schedulePolling();
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "评测创建失败";
  } finally {
    creating.value = false;
  }
}
async function openDetail(id: string) {
  detail.value = await getEvaluation(id);
  detailVisible.value = true;
}
async function download(run: EvaluationRun, format: "json" | "markdown") {
  const blob =
    format === "markdown"
      ? await exportEvaluationMarkdown(run.id)
      : await exportEvaluation(run.id);
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download =
    format === "markdown"
      ? "evaluation-report.md"
      : `evaluation-${run.id}.json`;
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}
async function loadAudits() {
  error.value = "";
  try {
    audits.value = (
      await listAuditLogs({
        request_id: auditRequestID.value || undefined,
        action: auditAction.value || undefined,
        result: auditResult.value || undefined,
        debug: auditDebug.value || undefined,
        page_size: 100
      })
    ).items;
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "审计查询失败";
  }
}
async function loadMetrics() {
  error.value = "";
  try {
    metrics.value = (
      await listMessageMetrics({
        request_id: metricRequestID.value || undefined,
        outcome: metricOutcome.value || undefined,
        page_size: 100
      })
    ).items;
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "运行观测查询失败";
  }
}
function changeTab(name: string) {
  if (name === "audit" && !audits.value.length) loadAudits();
  if (name === "metrics" && !metrics.value.length) loadMetrics();
}
async function feedbackAdded(datasetID: string) {
  await loadDatasets();
  selectedDataset.value = datasetID;
  activeTab.value = "runs";
}
watch(importKB, async value => {
  importDocument.value = "";
  documents.value = value ? (await listDocuments(value)).items : [];
});
onMounted(load);
onUnmounted(clearTimer);
</script>

<template>
  <div class="pdl-page">
    <div class="mobile-desktop-guide">
      <h1>此管理功能请在桌面端操作</h1>
      <p>评测配置、审计和运行观测需要更大屏幕。</p>
      <el-button type="primary" @click="$router.push('/chat/workbench')"
        >前往问答</el-button
      >
    </div>
    <el-card class="desktop-only">
      <h1 class="sr-only">评测中心</h1>
      <el-alert
        v-if="error"
        type="error"
        :title="error"
        :closable="false"
        class="mb-4"
      />
      <el-tabs v-model="activeTab" @tab-change="changeTab">
        <el-tab-pane label="评测运行" name="runs">
          <section class="pdl-evaluation-import">
            <h2 class="pdl-section-title">导入金标准数据集</h2>
            <p class="pdl-section-description">
              导入包含问题、预期来源和答案的 JSON 数据集。
            </p>
            <div class="pdl-evaluation-form">
              <el-select
                v-model="importKB"
                placeholder="选择知识库"
                aria-label="评测知识库"
              >
                <el-option
                  v-for="kb in kbs"
                  :key="kb.id"
                  :label="kb.name"
                  :value="kb.id"
                />
              </el-select>
              <el-select
                v-model="importDocument"
                placeholder="选择标准文档"
                aria-label="标准文档"
                :disabled="!importKB"
              >
                <el-option
                  v-for="doc in documents"
                  :key="doc.id"
                  :label="doc.filename"
                  :value="doc.id"
                />
              </el-select>
              <el-input
                v-model="importVersion"
                placeholder="数据集版本"
                aria-label="数据集版本"
              />
              <label class="pdl-golden-file">
                <span class="pdl-golden-file-action">选择 JSON 文件</span>
                <span class="pdl-golden-file-name">
                  {{ goldenFile?.name || "未选择文件" }}
                </span>
                <input
                  aria-label="金标准 JSON 文件"
                  type="file"
                  accept=".json,application/json"
                  @change="readGolden"
                />
              </label>
              <el-button
                :loading="importing"
                :disabled="!canImport"
                @click="importDataset"
                >导入数据集</el-button
              >
            </div>
            <p v-if="goldenFile" class="pdl-page-description">
              {{ goldenFile.name }} 已读取，导入时会校验问题、来源和哈希。
            </p>
          </section>
          <h2 class="pdl-section-title">评测运行</h2>
          <p class="pdl-section-description">
            选择已冻结的数据集创建运行，并查看历史结果。
          </p>
          <div class="pdl-run-actions">
            <div>
              <el-select
                v-model="selectedDataset"
                placeholder="选择数据集"
                aria-label="运行数据集"
              >
                <el-option
                  v-for="dataset in datasets"
                  :key="dataset.id"
                  :label="`${dataset.version} · ${dataset.case_count} 条`"
                  :value="dataset.id"
                />
              </el-select>
              <span v-if="selectedDatasetInfo" class="pdl-dataset-hash"
                >SHA-256：{{
                  selectedDatasetInfo.content_sha256.slice(0, 16)
                }}…</span
              >
            </div>
            <el-button
              type="primary"
              :loading="creating"
              :disabled="!selectedDataset"
              @click="startRun"
              >新建评测运行</el-button
            >
          </div>
          <el-table
            v-loading="loading"
            :data="runs"
            empty-text="暂无产品评测运行。导入数据集后即可创建。"
          >
            <el-table-column label="运行时间" min-width="160"
              ><template #default="{ row }">{{
                time(row.created_at)
              }}</template></el-table-column
            >
            <el-table-column label="配置" min-width="160"
              ><template #default="{ row }"
                >{{ row.config_snapshot.chat_model }} /
                {{ row.config_snapshot.embedding_space?.model }}</template
              ></el-table-column
            >
            <el-table-column label="状态" width="110">
              <template #default="{ row }">
                <PdlStatus
                  :label="labelOf(evaluationStatusLabels, row.status)"
                  :tone="statusTone(row.status)"
                />
              </template>
            </el-table-column>
            <el-table-column
              label="Recall@5"
              width="110"
              align="right"
              header-align="right"
              ><template #default="{ row }">{{
                percent(row.metrics.recall_at_5)
              }}</template></el-table-column
            >
            <el-table-column
              label="拒答率"
              width="100"
              align="right"
              header-align="right"
              ><template #default="{ row }">{{
                percent(row.metrics.rejection_rate)
              }}</template></el-table-column
            >
            <el-table-column
              label="引用率"
              width="100"
              align="right"
              header-align="right"
              ><template #default="{ row }">{{
                percent(row.metrics.citation_mapping_rate)
              }}</template></el-table-column
            >
            <el-table-column
              label="操作"
              width="250"
              fixed="right"
              align="right"
              header-align="right"
              ><template #default="{ row }"
                ><el-button link @click="openDetail(row.id)">查看</el-button
                ><el-button link @click="download(row, 'json')"
                  >导出 JSON</el-button
                ><el-button link @click="download(row, 'markdown')"
                  >导出 Markdown</el-button
                ></template
              ></el-table-column
            >
          </el-table>
        </el-tab-pane>
        <el-tab-pane label="反馈闭环" name="feedback">
          <FeedbackClosure @added="feedbackAdded" />
        </el-tab-pane>
        <el-tab-pane label="用量与存储" name="usage">
          <UsagePanel />
        </el-tab-pane>
        <el-tab-pane label="审计查询" name="audit">
          <div class="pdl-filter-bar">
            <el-input
              v-model="auditRequestID"
              placeholder="请求 ID"
              clearable
            />
            <el-input
              v-model="auditAction"
              placeholder="动作，如 chat.completion"
              clearable
            />
            <el-select v-model="auditResult" placeholder="全部结果" clearable
              ><el-option label="成功" value="success" /><el-option
                label="失败"
                value="failed" /><el-option label="拒绝" value="forbidden"
            /></el-select>
            <el-select v-model="auditDebug" aria-label="审计记录类型">
              <el-option label="普通记录" value="" />
              <el-option label="仅调试记录" value="true" />
              <el-option label="全部记录" value="include" />
            </el-select>
            <el-button @click="loadAudits">查询</el-button>
          </div>
          <el-table :data="audits" empty-text="没有匹配的审计记录">
            <el-table-column prop="user_hash" label="用户哈希" width="140" />
            <el-table-column prop="action" label="动作" min-width="180" />
            <el-table-column prop="object_type" label="对象" width="140" />
            <el-table-column label="结果" width="100">
              <template #default="{ row }">
                <PdlStatus
                  :label="labelOf(evaluationStatusLabels, row.result)"
                  :tone="statusTone(row.result)"
                />
              </template>
            </el-table-column>
            <el-table-column
              prop="request_id"
              label="请求 ID"
              min-width="240"
            />
            <el-table-column label="时间" min-width="160"
              ><template #default="{ row }">{{
                time(row.created_at)
              }}</template></el-table-column
            >
          </el-table>
        </el-tab-pane>
        <el-tab-pane label="运行观测" name="metrics">
          <div class="pdl-filter-bar">
            <el-input
              v-model="metricRequestID"
              placeholder="请求 ID"
              clearable
            />
            <el-select v-model="metricOutcome" placeholder="全部结果" clearable
              ><el-option label="回答完成" value="answered" /><el-option
                label="资料不足"
                value="no_evidence" /><el-option
                label="失败"
                value="failed" /><el-option label="已取消" value="cancelled"
            /></el-select>
            <el-button @click="loadMetrics">查询</el-button>
          </div>
          <el-table :data="metrics" empty-text="没有匹配的运行指标">
            <el-table-column prop="user_hash" label="用户哈希" width="130" />
            <el-table-column prop="model" label="模型" min-width="140" />
            <el-table-column
              prop="candidate_count"
              label="候选数"
              width="80"
              align="right"
              header-align="right"
            />
            <el-table-column
              prop="context_chunk_count"
              label="采用分块"
              width="90"
              align="right"
              header-align="right"
            />
            <el-table-column label="结果" width="110">
              <template #default="{ row }">
                <PdlStatus
                  :label="labelOf(documentStatusLabels, row.outcome)"
                  :tone="statusTone(row.outcome)"
                />
              </template>
            </el-table-column>
            <el-table-column
              label="Tokens"
              width="110"
              align="right"
              header-align="right"
              ><template #default="{ row }"
                >{{ row.prompt_tokens ?? 0 }} /
                {{ row.completion_tokens ?? 0 }}</template
              ></el-table-column
            >
            <el-table-column
              prop="latency_ms"
              label="延迟 ms"
              width="100"
              align="right"
              header-align="right"
            />
            <el-table-column label="反馈" width="110">
              <template #default="{ row }">
                {{ labelOf(evaluationStatusLabels, row.feedback) }}
              </template>
            </el-table-column>
            <el-table-column
              prop="request_id"
              label="请求 ID"
              min-width="230"
            />
          </el-table>
        </el-tab-pane>
      </el-tabs>
    </el-card>
    <el-dialog v-model="detailVisible" title="评测运行详情" width="90%">
      <template v-if="detail">
        <el-descriptions :column="4" border class="mb-4"
          ><el-descriptions-item label="状态">
            <PdlStatus
              :label="labelOf(evaluationStatusLabels, detail.status)"
              :tone="statusTone(detail.status)"
            /> </el-descriptions-item
          ><el-descriptions-item label="Recall@5">{{
            percent(detail.metrics.recall_at_5)
          }}</el-descriptions-item
          ><el-descriptions-item label="拒答率">{{
            percent(detail.metrics.rejection_rate)
          }}</el-descriptions-item
          ><el-descriptions-item label="引用率">{{
            percent(detail.metrics.citation_mapping_rate)
          }}</el-descriptions-item></el-descriptions
        >
        <p class="pdl-request-id mb-4">请求 ID：{{ detail.request_id }}</p>
        <el-table :data="detail.results" max-height="520">
          <el-table-column prop="case_id" label="用例" width="110" />
          <el-table-column
            prop="question"
            label="问题"
            min-width="220"
            show-overflow-tooltip
          />
          <el-table-column label="命中" width="80"
            ><template #default="{ row }">{{
              row.hit === null || row.hit === undefined
                ? "—"
                : row.hit
                  ? "是"
                  : "否"
            }}</template></el-table-column
          >
          <el-table-column label="结果" width="110">
            <template #default="{ row }">
              <PdlStatus
                :label="labelOf(documentStatusLabels, row.outcome)"
                :tone="statusTone(row.outcome)"
              />
            </template>
          </el-table-column>
          <el-table-column label="引用" width="90"
            ><template #default="{ row }">{{
              row.citation_correct === null ||
              row.citation_correct === undefined
                ? "—"
                : row.citation_correct
                  ? "正确"
                  : "错误"
            }}</template></el-table-column
          >
          <el-table-column
            prop="latency_ms"
            label="延迟 ms"
            width="100"
            align="right"
            header-align="right"
          />
          <el-table-column
            prop="error"
            label="失败原因"
            min-width="180"
            show-overflow-tooltip
          />
        </el-table>
      </template>
    </el-dialog>
  </div>
</template>

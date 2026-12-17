<template>
  <section class="feedback-closure">
    <div class="feedback-toolbar">
      <el-select v-model="status" aria-label="反馈处理状态" @change="load">
        <el-option label="待处理" value="pending" />
        <el-option label="已加入金标准" value="added" />
        <el-option label="全部" value="" />
      </el-select>
      <el-button :loading="loading" @click="load">刷新</el-button>
    </div>
    <el-alert
      v-if="error"
      type="error"
      :title="error"
      :closable="false"
      class="mb-4"
    />
    <el-table v-loading="loading" :data="items" empty-text="暂无无用反馈">
      <el-table-column
        prop="question"
        label="用户问题"
        min-width="260"
        show-overflow-tooltip
      />
      <el-table-column prop="model" label="模型" min-width="150" />
      <el-table-column label="处理状态" width="150">
        <template #default="{ row }">
          <PdlStatus
            :label="row.status === 'added' ? '已加入金标准' : '待处理'"
            :tone="row.status === 'added' ? 'success' : 'warning'"
          />
        </template>
      </el-table-column>
      <el-table-column label="数据集版本" min-width="150">
        <template #default="{ row }">{{ row.dataset_version || "—" }}</template>
      </el-table-column>
      <el-table-column label="反馈时间" min-width="170">
        <template #default="{ row }">{{ time(row.created_at) }}</template>
      </el-table-column>
      <el-table-column
        label="操作"
        width="130"
        fixed="right"
        align="right"
        header-align="right"
      >
        <template #default="{ row }">
          <el-button link @click="open(row.message_id)">
            {{ row.status === "added" ? "查看关联" : "处理反馈" }}
          </el-button>
        </template>
      </el-table-column>
    </el-table>

    <el-dialog v-model="visible" title="无用反馈处理" width="720px">
      <template v-if="detail">
        <el-alert
          v-if="detail.link"
          type="success"
          :title="`已加入 ${detail.link.dataset_version}，用例 ${detail.link.case_id}`"
          :closable="false"
          class="mb-4"
        />
        <div class="feedback-context">
          <h3>用户问题</h3>
          <p>{{ detail.question }}</p>
          <h3>助手回答</h3>
          <p>{{ detail.answer }}</p>
        </div>
        <template v-if="!detail.link">
          <el-form label-position="top">
            <el-form-item label="基础数据集" required>
              <el-select
                v-model="form.dataset_id"
                class="w-full"
                @change="selectDataset"
              >
                <el-option
                  v-for="dataset in datasets"
                  :key="dataset.id"
                  :label="`${dataset.version} · ${dataset.case_count} 条`"
                  :value="dataset.id"
                />
              </el-select>
              <p class="feedback-hint">
                系统会复制基础数据集并创建新版本，不修改已冻结内容。
              </p>
            </el-form-item>
            <el-form-item label="新数据集版本" required>
              <el-input v-model="form.version" maxlength="128" />
            </el-form-item>
            <el-form-item label="用例类型">
              <el-radio-group
                v-model="form.answerable"
                @change="selectAnswerable"
              >
                <el-radio :value="true">可回答</el-radio>
                <el-radio :value="false">不可回答</el-radio>
              </el-radio-group>
            </el-form-item>
            <el-form-item
              v-if="form.answerable && citations.length"
              label="使用引用来源"
            >
              <el-select
                v-model="selectedCitation"
                class="w-full"
                @change="selectCitation"
              >
                <el-option
                  v-for="citation in citations"
                  :key="citation.id"
                  :label="`[${citation.ordinal}] ${citation.filename}`"
                  :value="citation.id"
                />
              </el-select>
            </el-form-item>
            <el-form-item v-if="form.answerable" label="标准原文" required>
              <el-input
                v-model="form.source_text"
                type="textarea"
                :rows="5"
                maxlength="20000"
                placeholder="必须来自基础数据集标准文档的当前分块"
              />
            </el-form-item>
            <el-alert
              v-if="formError"
              type="error"
              :title="formError"
              :closable="false"
              class="mb-4"
            />
          </el-form>
        </template>
      </template>
      <template #footer>
        <el-button @click="visible = false">关闭</el-button>
        <el-button
          v-if="detail && !detail.link"
          type="primary"
          :loading="saving"
          :disabled="!form.dataset_id || !form.version.trim()"
          @click="submit"
        >
          创建新数据集版本
        </el-button>
      </template>
    </el-dialog>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from "vue";
import { ElMessage } from "element-plus";
import {
  addFeedbackGolden,
  getFeedback,
  listEvaluationDatasets,
  listFeedback
} from "@/api/evaluation";
import type {
  EvaluationDataset,
  FeedbackDetail,
  FeedbackItem
} from "@/api/evaluation";
import PdlStatus from "@/components/PdlStatus/index.vue";

const emit = defineEmits<{ added: [datasetID: string] }>();
const items = ref<FeedbackItem[]>([]);
const datasets = ref<EvaluationDataset[]>([]);
const status = ref("pending");
const loading = ref(false);
const error = ref("");
const visible = ref(false);
const saving = ref(false);
const detail = ref<FeedbackDetail>();
const selectedCitation = ref("");
const formError = ref("");
const form = reactive({
  dataset_id: "",
  version: "",
  answerable: true,
  document_id: "",
  source_text: "",
  heading_path: [] as string[]
});
const citations = computed(
  () => detail.value?.citations.filter(item => item.accessible) || []
);

function time(value: string) {
  return new Date(value).toLocaleString("zh-CN");
}
function versionName() {
  const now = new Date();
  const stamp = now.toISOString().slice(0, 16).replace(/[-:T]/g, "");
  return `feedback-${stamp}`;
}
async function load() {
  loading.value = true;
  error.value = "";
  try {
    const [feedback, datasetResult] = await Promise.all([
      listFeedback({
        value: "not_helpful",
        status: status.value,
        page_size: 100
      }),
      listEvaluationDatasets()
    ]);
    items.value = feedback.items;
    datasets.value = datasetResult.items;
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "反馈加载失败";
  } finally {
    loading.value = false;
  }
}
function selectDataset() {
  const dataset = datasets.value.find(item => item.id === form.dataset_id);
  form.document_id = dataset?.document_id || "";
}
function selectCitation() {
  const citation = citations.value.find(
    item => item.id === selectedCitation.value
  );
  if (!citation) return;
  form.source_text = citation.content || "";
  form.document_id = citation.document_id || form.document_id;
  form.heading_path = citation.heading_path || [];
  const matching = datasets.value.find(
    item => item.document_id === citation.document_id
  );
  if (matching) {
    form.dataset_id = matching.id;
    form.document_id = matching.document_id;
  }
}
function selectAnswerable() {
  if (!form.answerable) form.source_text = "";
  else if (citations.value.length) {
    selectedCitation.value = citations.value[0].id;
    selectCitation();
  }
}
async function open(id: string) {
  formError.value = "";
  try {
    detail.value = await getFeedback(id);
    visible.value = true;
    form.version = versionName();
    form.answerable =
      detail.value.outcome !== "no_evidence" && citations.value.length > 0;
    form.source_text = "";
    form.heading_path = [];
    const firstCitation = citations.value[0];
    const matching = datasets.value.find(
      item => item.document_id === firstCitation?.document_id
    );
    form.dataset_id = matching?.id || datasets.value[0]?.id || "";
    selectDataset();
    selectedCitation.value = firstCitation?.id || "";
    if (form.answerable && firstCitation) selectCitation();
  } catch (cause) {
    ElMessage.error(
      cause instanceof Error ? cause.message : "反馈详情加载失败"
    );
  }
}
async function submit() {
  if (!detail.value || saving.value) return;
  if (form.answerable && !form.source_text.trim()) {
    formError.value = "可回答用例必须填写标准原文";
    return;
  }
  saving.value = true;
  formError.value = "";
  try {
    const result = await addFeedbackGolden(detail.value.message_id, {
      dataset_id: form.dataset_id,
      version: form.version.trim(),
      answerable: form.answerable,
      document_id: form.document_id,
      source_text: form.source_text,
      heading_path: form.heading_path
    });
    ElMessage.success("已创建包含该反馈的新数据集版本");
    visible.value = false;
    await load();
    emit("added", result.dataset_id);
  } catch (cause) {
    formError.value = cause instanceof Error ? cause.message : "加入金标准失败";
  } finally {
    saving.value = false;
  }
}
onMounted(load);
</script>

<style scoped>
.feedback-toolbar {
  display: flex;
  gap: 12px;
  justify-content: flex-end;
  margin-bottom: 20px;
}

.feedback-toolbar .el-select {
  width: 180px;
}

.feedback-context {
  max-height: 300px;
  padding: 16px;
  margin-bottom: 20px;
  overflow-y: auto;
  background: var(--pdl-bg-page);
  border-radius: 6px;
}

.feedback-context h3 {
  margin: 0 0 8px;
  font-size: 13px;
  font-weight: 600;
}

.feedback-context p {
  margin: 0 0 16px;
  line-height: 24px;
  white-space: pre-wrap;
}

.feedback-context p:last-child {
  margin-bottom: 0;
}

.feedback-hint {
  margin: 6px 0 0;
  font-size: 12px;
  line-height: 18px;
  color: var(--pdl-text-secondary);
}
</style>

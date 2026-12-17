<script setup lang="ts">
import { computed, ref } from "vue";
import { runRetrievalTest } from "@/api/knowledge";
import type { RetrievalCandidate, RetrievalTestResult } from "@/api/knowledge";
import PdlStatus from "@/components/PdlStatus/index.vue";

const props = defineProps<{ kbId: string }>();
const question = ref("");
const result = ref<RetrievalTestResult>();
const loading = ref(false);
const error = ref("");
const thresholdPercent = computed(
  () => Math.max(0, Math.min(1, result.value?.threshold ?? 0)) * 100
);

function score(value: number) {
  return value.toFixed(4);
}
function status(candidate: RetrievalCandidate): {
  label: string;
  tone: "success" | "warning" | "neutral";
} {
  if (candidate.selected)
    return { label: `上下文 #${candidate.context_rank}`, tone: "success" };
  if (candidate.below_threshold) return { label: "低于阈值", tone: "neutral" };
  if (candidate.duplicate) return { label: "重复去重", tone: "warning" };
  return { label: "未进入 Top 8", tone: "neutral" };
}
async function submit() {
  if (!question.value.trim() || loading.value) return;
  loading.value = true;
  error.value = "";
  try {
    result.value = await runRetrievalTest(props.kbId, question.value.trim());
  } catch (cause) {
    result.value = undefined;
    error.value =
      cause instanceof Error ? cause.message : "检索测试失败，请重试";
  } finally {
    loading.value = false;
  }
}
</script>

<template>
  <section class="retrieval-test" aria-labelledby="retrieval-test-title">
    <div class="retrieval-intro">
      <div>
        <h2 id="retrieval-test-title" class="pdl-section-title">检索测试</h2>
        <p>只执行真实向量检索，不调用 Chat，也不生成会话或消息记录。</p>
      </div>
      <span class="debug-badge">调试模式</span>
    </div>
    <form class="retrieval-form" @submit.prevent="submit">
      <el-input
        v-model="question"
        type="textarea"
        :rows="3"
        maxlength="2000"
        show-word-limit
        aria-label="检索测试问题"
        placeholder="输入要排查的问题；多轮问题请输入改写后的实际检索问题"
        @keydown.ctrl.enter="submit"
      />
      <el-button
        type="primary"
        :loading="loading"
        :disabled="!question.trim()"
        native-type="submit"
      >
        开始检索
      </el-button>
    </form>
    <el-alert v-if="error" type="error" :title="error" :closable="false" />
    <template v-if="result">
      <div class="retrieval-summary">
        <span>实际检索问题：{{ result.question }}</span>
        <span
          >{{ result.embedding_space.model }} · 第
          {{ result.embedding_space.generation }} 代</span
        >
        <span
          >候选 {{ result.candidate_count }} 条 · 入选
          {{ result.selected_count }} 条</span
        >
      </div>
      <div class="threshold-chart" aria-label="相似度阈值线">
        <div class="threshold-labels">
          <span>0</span><span>相似度</span><span>1</span>
        </div>
        <div class="threshold-track">
          <span
            v-for="candidate in result.candidates"
            :key="candidate.chunk_id"
            class="candidate-point"
            :class="{
              'is-selected': candidate.selected,
              'is-below': candidate.below_threshold
            }"
            :style="{
              left: `${Math.max(0, Math.min(1, candidate.similarity)) * 100}%`
            }"
            :title="`#${candidate.rank} ${score(candidate.similarity)}`"
          />
          <span
            class="threshold-line"
            :style="{ left: `${thresholdPercent}%` }"
          />
        </div>
        <span class="threshold-value" :style="{ left: `${thresholdPercent}%` }">
          阈值 {{ score(result.threshold) }}
        </span>
      </div>
      <el-alert
        v-if="!result.candidates.length"
        type="info"
        title="当前授权文档中没有召回候选，请检查文档解析、索引和启用状态。"
        :closable="false"
      />
      <el-table v-else :data="result.candidates" row-key="chunk_id">
        <el-table-column
          prop="rank"
          label="排名"
          width="70"
          align="right"
          header-align="right"
        />
        <el-table-column label="文档与章节" min-width="180">
          <template #default="{ row }">
            <div class="candidate-document">{{ row.document_name }}</div>
            <div class="candidate-heading">
              {{ row.heading_path.join(" / ") || "未分章节" }}
            </div>
          </template>
        </el-table-column>
        <el-table-column label="分块内容" min-width="300">
          <template #default="{ row }">
            <div class="candidate-content" :title="row.content">
              {{ row.content }}
            </div>
            <div class="candidate-heading">{{ row.token_count }} Tokens</div>
          </template>
        </el-table-column>
        <el-table-column
          label="相似度"
          width="100"
          align="right"
          header-align="right"
        >
          <template #default="{ row }"
            ><span class="candidate-score">{{
              score(row.similarity)
            }}</span></template
          >
        </el-table-column>
        <el-table-column
          label="判定"
          width="140"
          align="right"
          header-align="right"
        >
          <template #default="{ row }">
            <PdlStatus :label="status(row).label" :tone="status(row).tone" />
          </template>
        </el-table-column>
      </el-table>
    </template>
  </section>
</template>

<style scoped>
.retrieval-intro,
.retrieval-form,
.retrieval-summary {
  display: flex;
  gap: 16px;
  align-items: flex-start;
  justify-content: space-between;
}

.retrieval-intro p,
.retrieval-summary {
  margin: 6px 0 0;
  font-size: 13px;
  color: var(--pdl-text-secondary);
}

.debug-badge {
  padding: 3px 9px;
  font-size: 12px;
  color: var(--pdl-text-secondary);
  white-space: nowrap;
  border: 1px solid var(--pdl-border);
  border-radius: 4px;
}

.retrieval-form {
  align-items: flex-end;
  margin: 20px 0;
}

.retrieval-form .el-textarea {
  flex: 1;
}

.retrieval-form .el-button {
  margin-bottom: 22px;
}

.retrieval-summary {
  flex-wrap: wrap;
  justify-content: flex-start;
  padding: 12px 0;
  border-top: 1px solid var(--pdl-border);
}

.threshold-chart {
  position: relative;
  padding: 8px 8px 38px;
  margin-bottom: 20px;
}

.threshold-labels {
  display: flex;
  justify-content: space-between;
  margin-bottom: 8px;
  font-size: 12px;
  color: var(--pdl-text-secondary);
}

.threshold-track {
  position: relative;
  height: 8px;
  background: var(--pdl-bg-page);
  border-radius: 4px;
}

.threshold-line {
  position: absolute;
  top: -7px;
  width: 2px;
  height: 22px;
  background: var(--pdl-warning);
}

.threshold-value {
  position: absolute;
  bottom: 6px;
  font-size: 12px;
  color: var(--pdl-warning);
  white-space: nowrap;
  transform: translateX(-50%);
}

.candidate-point {
  position: absolute;
  top: 1px;
  z-index: 2;
  width: 7px;
  height: 7px;
  background: var(--pdl-text-secondary);
  border-radius: 50%;
  transform: translateX(-50%);
}

.candidate-point.is-selected {
  background: var(--pdl-success);
}

.candidate-point.is-below {
  background: var(--pdl-border);
}

.candidate-document {
  color: var(--pdl-text-primary);
}

.candidate-heading {
  margin-top: 4px;
  font-size: 12px;
  color: var(--pdl-text-secondary);
}

.candidate-content {
  max-height: 120px;
  overflow: hidden;
  overflow-wrap: anywhere;
  white-space: pre-wrap;
}

.candidate-score {
  font-variant-numeric: tabular-nums;
}

@media (width <= 900px) {
  .retrieval-form {
    flex-direction: column;
    align-items: stretch;
  }

  .retrieval-form .el-button {
    margin-bottom: 0;
  }
}
</style>

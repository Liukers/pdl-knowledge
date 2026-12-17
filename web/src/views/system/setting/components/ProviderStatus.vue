<script setup lang="ts">
import { onMounted, ref } from "vue";
import { getProviderStatus } from "@/api/system";
import type { ProviderStatusReport } from "@/api/system";
import PdlStatus from "@/components/PdlStatus/index.vue";
import { providerStatusDisplay } from "@/utils/providerStatus";

const report = ref<ProviderStatusReport>();
const loading = ref(false);
const error = ref("");
const providers = [
  { key: "chat" as const, title: "Chat Provider" },
  { key: "embedding" as const, title: "Embedding Provider" }
];

async function load() {
  loading.value = true;
  error.value = "";
  try {
    report.value = await getProviderStatus();
  } catch (cause) {
    error.value =
      cause instanceof Error ? cause.message : "模型状态读取失败，请重试";
  } finally {
    loading.value = false;
  }
}
onMounted(load);
</script>

<template>
  <section v-loading="loading" class="provider-status" aria-label="模型状态">
    <el-alert
      type="info"
      title="状态来自配置检查和真实请求结果；页面不读取、不保存也不显示 API Key。"
      :closable="false"
      class="provider-notice"
    />
    <el-alert
      v-if="error"
      type="error"
      :title="error"
      :closable="false"
      class="provider-notice"
    />
    <div v-if="report" class="provider-grid">
      <article
        v-for="provider in providers"
        :key="provider.key"
        class="provider-card"
        :data-provider="provider.key"
      >
        <header>
          <h3>{{ provider.title }}</h3>
          <PdlStatus
            :label="
              providerStatusDisplay(report.providers[provider.key].status).label
            "
            :tone="
              providerStatusDisplay(report.providers[provider.key].status).tone
            "
          />
        </header>
        <dl>
          <div>
            <dt>模型</dt>
            <dd>{{ report.providers[provider.key].model || "未设置" }}</dd>
          </div>
          <div v-if="report.providers[provider.key].vendor">
            <dt>厂商配置</dt>
            <dd>{{ report.providers[provider.key].vendor }}</dd>
          </div>
          <div>
            <dt>状态依据</dt>
            <dd>{{ report.providers[provider.key].reason }}</dd>
          </div>
        </dl>
        <p>{{ report.providers[provider.key].guidance }}</p>
      </article>
    </div>
    <el-button class="provider-refresh" :loading="loading" @click="load">
      刷新状态
    </el-button>
  </section>
</template>

<style scoped>
.provider-notice {
  margin-bottom: 16px;
}

.provider-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 16px;
}

.provider-card {
  padding: 20px;
  border: 1px solid var(--pdl-border);
  border-radius: 8px;
}

.provider-card header {
  display: flex;
  gap: 16px;
  align-items: center;
  justify-content: space-between;
}

.provider-card h3 {
  margin: 0;
  font-size: 16px;
}

.provider-card dl > div {
  display: grid;
  grid-template-columns: 80px minmax(0, 1fr);
  gap: 12px;
  margin-top: 16px;
}

.provider-card dt {
  color: var(--pdl-text-secondary);
}

.provider-card dd {
  margin: 0;
  overflow-wrap: anywhere;
}

.provider-card p {
  margin: 16px 0 0;
  line-height: 22px;
  color: var(--pdl-text-secondary);
}

.provider-refresh {
  margin-top: 16px;
}

@media (width <= 900px) {
  .provider-grid {
    grid-template-columns: 1fr;
  }
}
</style>

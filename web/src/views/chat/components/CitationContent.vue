<script setup lang="ts">
import type { CitationDetail } from "@/api/chat";

defineOptions({ name: "CitationContent" });
defineProps<{
  citation?: CitationDetail;
  loading: boolean;
  error: string;
}>();
const emit = defineEmits<{
  retry: [];
  original: [target: { documentId: string; version?: number }];
}>();
</script>

<template>
  <div class="pdl-citation-content" aria-live="polite">
    <el-skeleton v-if="loading" :rows="6" animated />
    <template v-else-if="error">
      <el-alert type="error" :title="error" :closable="false" />
      <el-button class="mt-4" @click="emit('retry')">重新加载</el-button>
    </template>
    <div
      v-else-if="citation?.accessible === false"
      class="pdl-citation-unavailable"
    >
      <h3>来源已不可访问</h3>
      <p>文档可能已删除、停用，或你已不再拥有该知识库权限。</p>
    </div>
    <article v-else-if="citation" class="pdl-citation-document">
      <h3>{{ citation.filename || "原文引用" }}</h3>
      <p v-if="citation.heading_path?.length" class="pdl-citation-path">
        {{ citation.heading_path.join(" / ") }}
      </p>
      <el-button
        v-if="citation.document_id"
        link
        class="mb-4"
        @click="
          emit('original', {
            documentId: citation.document_id,
            version: citation.document_version
          })
        "
      >
        查看原文
      </el-button>
      <p class="pdl-citation-text">
        {{ citation.content || citation.snippet }}
      </p>
      <p
        v-if="citation.document_version || citation.current_version"
        class="pdl-citation-version"
      >
        引用版本：{{ citation.document_version || citation.current_version }}
      </p>
    </article>
  </div>
</template>

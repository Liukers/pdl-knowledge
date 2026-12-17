<template>
  <span class="pdl-status" :class="`is-${tone}`">
    {{ label }}
  </span>
</template>

<script setup lang="ts">
withDefaults(
  defineProps<{
    label: string;
    tone?: "success" | "info" | "warning" | "danger" | "neutral";
  }>(),
  { tone: "neutral" }
);

defineOptions({ name: "PdlStatus" });
</script>

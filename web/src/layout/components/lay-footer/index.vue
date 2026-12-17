<template>
  <footer class="layout-footer">
    <span>Powered by</span>
    <img src="/pdl-wordmark-black.svg" alt="PDL" />
  </footer>
</template>

<script setup lang="ts">
// Powered by PDL
</script>

<style lang="scss" scoped>
.layout-footer {
  display: flex;
  gap: 6px;
  align-items: center;
  justify-content: center;
  width: 100%;
  padding: 0 0 8px;
  font-size: 12px;
  color: var(--pdl-text-secondary);
}

.layout-footer img {
  width: auto;
  height: 12px;
  vertical-align: middle;
}
</style>

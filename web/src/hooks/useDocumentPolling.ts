import { onMounted, onUnmounted, ref } from "vue";
import type { DocumentInfo } from "@/api/knowledge";

const ACTIVE_STATES = [
  "uploaded",
  "queued",
  "parsing",
  "chunking",
  "embedding",
  "indexing"
];
export const hasActiveDocuments = (documents: DocumentInfo[]) =>
  documents.some(item =>
    ACTIVE_STATES.includes(item.latest_status || item.status)
  );

export function useDocumentPolling(fetcher: () => Promise<DocumentInfo[]>) {
  const documents = ref<DocumentInfo[]>([]);
  const loading = ref(false);
  const error = ref("");
  let timer: number | undefined;
  let stopped = true;

  function clear() {
    if (timer !== undefined) window.clearTimeout(timer);
    timer = undefined;
  }
  function schedule() {
    clear();
    if (stopped || !hasActiveDocuments(documents.value)) return;
    timer = window.setTimeout(refresh, document.hidden ? 10000 : 2000);
  }
  async function refresh() {
    if (stopped) return;
    loading.value = true;
    try {
      documents.value = await fetcher();
      error.value = "";
    } catch (cause) {
      error.value = cause instanceof Error ? cause.message : "加载失败";
    } finally {
      loading.value = false;
      schedule();
    }
  }
  function visibilityChanged() {
    if (document.hidden) schedule();
    else refresh();
  }
  onMounted(() => {
    stopped = false;
    document.addEventListener("visibilitychange", visibilityChanged);
    refresh();
  });
  onUnmounted(() => {
    stopped = true;
    clear();
    document.removeEventListener("visibilitychange", visibilityChanged);
  });
  return {
    documents,
    loading,
    error,
    refresh,
    stop: () => {
      stopped = true;
      clear();
    }
  };
}

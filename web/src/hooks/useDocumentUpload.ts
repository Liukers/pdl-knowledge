import { ref } from "vue";

export function useDocumentUpload() {
  const selectedFile = ref<File | null>(null);
  const uploading = ref(false);
  const error = ref("");

  function choose(file: File | null) {
    if (!uploading.value) {
      selectedFile.value = file;
      error.value = "";
    }
  }

  async function submit(task: (file: File) => Promise<unknown>) {
    if (!selectedFile.value || uploading.value) return false;
    uploading.value = true;
    error.value = "";
    try {
      await task(selectedFile.value);
      selectedFile.value = null;
      return true;
    } catch (cause) {
      error.value = cause instanceof Error ? cause.message : "上传失败";
      return false;
    } finally {
      uploading.value = false;
    }
  }

  return { selectedFile, uploading, error, choose, submit };
}

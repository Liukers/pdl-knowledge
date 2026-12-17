import { describe, expect, it, vi } from "vitest";
import { useDocumentUpload } from "../src/hooks/useDocumentUpload";

describe("document upload state", () => {
  it("ignores duplicate submit while uploading", async () => {
    const state = useDocumentUpload();
    state.choose(new File(["text"], "a.md"));
    let release;
    const task = vi.fn(
      () =>
        new Promise<void>(resolve => {
          release = resolve;
        })
    );
    const first = state.submit(task);
    const second = state.submit(task);
    expect(task).toHaveBeenCalledTimes(1);
    release();
    expect(await first).toBe(true);
    expect(await second).toBe(false);
  });

  it("retains file on failure and clears after success", async () => {
    const state = useDocumentUpload();
    state.choose(new File(["text"], "a.md"));
    expect(
      await state.submit(() => Promise.reject(new Error("网络失败")))
    ).toBe(false);
    expect(state.selectedFile.value?.name).toBe("a.md");
    expect(state.error.value).toBe("网络失败");
    expect(await state.submit(() => Promise.resolve())).toBe(true);
    expect(state.selectedFile.value).toBeNull();
  });
});

import { mount } from "@vue/test-utils";
import { defineComponent, nextTick } from "vue";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  useDocumentPolling,
  hasActiveDocuments
} from "../src/hooks/useDocumentPolling";
import type { DocumentInfo } from "../src/api/knowledge";

const active: DocumentInfo = {
  id: "1",
  kb_id: "2",
  filename: "a.md",
  status: "queued",
  enabled: true
};
const ready: DocumentInfo = { ...active, status: "ready" };

describe("document polling", () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it("does not poll inactive documents and stops after unmount", async () => {
    const fetcher = vi.fn().mockResolvedValue([ready]);
    const wrapper = mount(
      defineComponent({
        setup() {
          useDocumentPolling(fetcher);
          return () => null;
        }
      })
    );
    await nextTick();
    await vi.advanceTimersByTimeAsync(2001);
    expect(fetcher).toHaveBeenCalledTimes(1);
    wrapper.unmount();
    await vi.advanceTimersByTimeAsync(20000);
    expect(fetcher).toHaveBeenCalledTimes(1);
  });

  it("uses hidden-page delay and stops timers on unmount", async () => {
    const fetcher = vi.fn().mockResolvedValue([active]);
    const wrapper = mount(
      defineComponent({
        setup() {
          useDocumentPolling(fetcher);
          return () => null;
        }
      })
    );
    await nextTick();
    await vi.advanceTimersByTimeAsync(2001);
    expect(fetcher.mock.calls.length).toBeGreaterThanOrEqual(2);
    Object.defineProperty(document, "hidden", {
      configurable: true,
      value: true
    });
    document.dispatchEvent(new Event("visibilitychange"));
    const calls = fetcher.mock.calls.length;
    await vi.advanceTimersByTimeAsync(9999);
    expect(fetcher.mock.calls.length).toBe(calls);
    wrapper.unmount();
    await vi.advanceTimersByTimeAsync(20000);
    expect(fetcher.mock.calls.length).toBe(calls);
  });

  it("keeps polling a new version while the current version remains ready", () => {
    expect(
      hasActiveDocuments([
        { ...ready, latest_version: 2, latest_status: "embedding" }
      ])
    ).toBe(true);
    expect(
      hasActiveDocuments([
        { ...ready, latest_version: 2, latest_status: "failed" }
      ])
    ).toBe(false);
  });
});

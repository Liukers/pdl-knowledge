import { afterEach, describe, expect, it, vi } from "vitest";
import {
  conversationMarkdown,
  copyText,
  safeConversationFilename
} from "@/utils/pdlExport";
import type { ConversationExportData } from "@/api/chat";

afterEach(() => {
  vi.restoreAllMocks();
  Object.defineProperty(navigator, "clipboard", {
    value: undefined,
    configurable: true
  });
});

describe("conversation export", () => {
  const data: ConversationExportData = {
    id: "internal-id",
    title: "年假咨询",
    created_at: "2026-12-04T08:00:00Z",
    messages: [
      {
        id: "user-1",
        role: "user",
        content: "年假多少天？",
        created_at: "2026-12-04T08:00:00Z",
        citations: []
      },
      {
        id: "assistant-1",
        role: "assistant",
        content: "每年十五天[1]。",
        created_at: "2026-12-04T08:00:01Z",
        citations: [
          {
            id: "citation-1",
            ordinal: 1,
            kb_id: "internal-kb",
            filename: "员工手册.md",
            heading_path: ["员工手册", "休假"],
            snippet: "正式员工每年带薪年假十五天。"
          }
        ]
      }
    ]
  };

  it("preserves questions, answers and historical sources", () => {
    const markdown = conversationMarkdown(data);
    expect(markdown).toContain("# 年假咨询");
    expect(markdown).toContain("年假多少天？");
    expect(markdown).toContain("每年十五天[1]。");
    expect(markdown).toContain("员工手册 / 休假");
    expect(markdown).not.toContain("internal-id");
  });

  it("cleans invalid filename characters and supplies a fallback", () => {
    expect(safeConversationFilename('员工/手册: "冬季"')).toBe(
      "员工-手册- -冬季-.md"
    );
    expect(safeConversationFilename("...")).toBe("PDL 会话.md");
  });
});

describe("copyText", () => {
  it("uses the browser clipboard when available", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true
    });
    await copyText("真实回答");
    expect(writeText).toHaveBeenCalledWith("真实回答");
  });

  it("uses the local fallback when clipboard permission fails", async () => {
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText: vi.fn().mockRejectedValue(new Error("denied")) },
      configurable: true
    });
    Object.defineProperty(document, "execCommand", {
      value: vi.fn().mockReturnValue(true),
      configurable: true
    });
    await copyText("回退回答");
    expect(document.execCommand).toHaveBeenCalledWith("copy");
  });
});

import { describe, expect, it } from "vitest";
import { conversationTitle, splitCitationText } from "../src/utils/pdlChat";

describe("chat display helpers", () => {
  it("splits citation markers without interpreting HTML", () => {
    expect(splitCitationText("结论[1]，补充[22]。<b>原文</b>")).toEqual([
      { text: "结论" },
      { text: "[1]", ordinal: 1 },
      { text: "，补充" },
      { text: "[22]", ordinal: 22 },
      { text: "。<b>原文</b>" }
    ]);
  });

  it("uses the first question as a bounded conversation title", () => {
    expect(conversationTitle("  年假多少天？  ")).toBe("年假多少天？");
    expect(
      conversationTitle("一二三四五六七八九十一二三四五六七八九十更多")
    ).toHaveLength(20);
    expect(conversationTitle(" ")).toBe("新会话");
  });
});

import { beforeEach, describe, expect, it, vi } from "vitest";
import { streamChat } from "../src/api/chat";

vi.mock("../src/utils/auth", () => ({
  getToken: () => ({ accessToken: "token" }),
  formatToken: (value: string) => `Bearer ${value}`
}));
const encoder = new TextEncoder();

describe("chat SSE client", () => {
  beforeEach(() => vi.restoreAllMocks());
  it("parses events across chunk boundaries", async () => {
    const events = [
      'event: meta\ndata: {"message_id":"m1"}\n\n',
      'event: token\ndata: {"text":"回答"}\n\n',
      'event: done\ndata: {"outcome":"answered"}\n\n'
    ];
    const stream = new ReadableStream({
      start(controller) {
        controller.enqueue(encoder.encode(events[0] + events[1].slice(0, 10)));
        controller.enqueue(encoder.encode(events[1].slice(10) + events[2]));
        controller.close();
      }
    });
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(new Response(stream, { status: 200 }))
    );
    const received: string[] = [];
    await streamChat(
      { question: "q" },
      {
        meta: () => received.push("meta"),
        token: data => received.push(data.text),
        done: data => received.push(data.outcome)
      },
      new AbortController().signal
    );
    expect(received).toEqual(["meta", "回答", "answered"]);
  });

  it("surfaces unified errors", async () => {
    vi.stubGlobal(
      "fetch",
      vi
        .fn()
        .mockResolvedValue(
          new Response(JSON.stringify({ message: "无权访问" }), { status: 403 })
        )
    );
    await expect(
      streamChat({}, {}, new AbortController().signal)
    ).rejects.toThrow("无权访问");
  });
});

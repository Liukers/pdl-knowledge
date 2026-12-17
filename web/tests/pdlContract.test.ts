import { describe, expect, it } from "vitest";
import {
  PDL_DOCUMENT_STATES,
  PDL_ERROR_HTTP,
  PDL_MESSAGE_OUTCOMES,
  PDL_ROLES,
  PDL_SSE_EVENTS
} from "../src/utils/pdlContract";

describe("PDL frozen contract", () => {
  it("keeps role and state ordering stable", () => {
    expect(PDL_ROLES).toEqual([
      "system_admin",
      "kb_admin",
      "editor",
      "reader",
      "guest"
    ]);
    expect(PDL_DOCUMENT_STATES).toEqual([
      "uploaded",
      "queued",
      "parsing",
      "chunking",
      "embedding",
      "indexing",
      "ready",
      "failed"
    ]);
    expect(PDL_MESSAGE_OUTCOMES).toEqual([
      "answered",
      "no_evidence",
      "cancelled",
      "failed"
    ]);
  });

  it("keeps SSE terminal events and error status mapping", () => {
    expect(PDL_SSE_EVENTS).toEqual([
      "meta",
      "token",
      "citations",
      "done",
      "error"
    ]);
    expect(PDL_ERROR_HTTP.UNAUTHORIZED).toBe(401);
    expect(PDL_ERROR_HTTP.FORBIDDEN).toBe(403);
    expect(PDL_ERROR_HTTP.PROVIDER_ERROR).toBe(502);
  });
});

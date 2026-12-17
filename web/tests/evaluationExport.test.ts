import { beforeEach, describe, expect, it, vi } from "vitest";
import {
  exportEvaluation,
  exportEvaluationMarkdown
} from "../src/api/evaluation";

const httpMock = vi.hoisted(() => ({ request: vi.fn() }));
vi.mock("@/utils/http", () => ({ http: httpMock }));

describe("evaluation exports", () => {
  beforeEach(() => httpMock.request.mockReset());

  it("keeps JSON export unchanged and uses an independent Markdown route", async () => {
    httpMock.request.mockResolvedValue(new Blob());
    await exportEvaluation("run-id");
    await exportEvaluationMarkdown("run-id");
    expect(httpMock.request.mock.calls).toEqual([
      ["get", "/v1/evaluations/run-id/export", { responseType: "blob" }],
      [
        "get",
        "/v1/evaluations/run-id/export/markdown",
        { responseType: "blob" }
      ]
    ]);
  });
});

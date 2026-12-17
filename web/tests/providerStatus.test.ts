import { describe, expect, it } from "vitest";
import { providerStatusDisplay } from "../src/utils/providerStatus";
import { PDL_ERROR_HTTP } from "../src/utils/pdlContract";

describe("provider status", () => {
  it("distinguishes configuration, verification and real request failure", () => {
    expect(providerStatusDisplay("not_configured").label).toBe("未配置");
    expect(providerStatusDisplay("placeholder").label).toBe("占位配置");
    expect(providerStatusDisplay("configured_unverified").label).toBe(
      "已配置，未验证"
    );
    expect(providerStatusDisplay("available").label).toBe("真实请求可用");
    expect(providerStatusDisplay("unavailable").label).toBe("最近调用失败");
    expect(providerStatusDisplay("placeholder").tone).not.toBe("success");
    expect(providerStatusDisplay("configured_unverified").tone).not.toBe(
      "success"
    );
  });

  it("keeps the configuration SSE error in the public contract", () => {
    expect(PDL_ERROR_HTTP.PROVIDER_NOT_CONFIGURED).toBe(503);
  });
});

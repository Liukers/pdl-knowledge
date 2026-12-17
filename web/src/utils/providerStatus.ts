import type { ProviderStatusValue } from "@/api/system";

export const providerStatusDisplay = (
  status: ProviderStatusValue
): {
  label: string;
  tone: "success" | "info" | "warning" | "danger" | "neutral";
} => {
  switch (status) {
    case "not_configured":
      return { label: "未配置", tone: "neutral" };
    case "placeholder":
      return { label: "占位配置", tone: "warning" };
    case "configured_unverified":
      return { label: "已配置，未验证", tone: "info" };
    case "available":
      return { label: "真实请求可用", tone: "success" };
    case "unavailable":
      return { label: "最近调用失败", tone: "danger" };
  }
};

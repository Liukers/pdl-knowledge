import type { ConversationExportData } from "@/api/chat";

export async function copyText(text: string) {
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text);
      return;
    } catch {
      // 非安全上下文或权限拒绝时继续使用本地回退。
    }
  }
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.style.position = "fixed";
  textarea.style.opacity = "0";
  document.body.appendChild(textarea);
  textarea.focus();
  textarea.select();
  const copied = document.execCommand?.("copy") ?? false;
  textarea.remove();
  if (!copied) throw new Error("浏览器未允许复制，请手动选择回答内容");
}

export function safeConversationFilename(title: string) {
  const cleaned = title
    .replace(/[<>:"/\\|?*\u0000-\u001f]/g, "-")
    .replace(/\s+/g, " ")
    .trim()
    .replace(/[. ]+$/g, "")
    .slice(0, 80);
  return `${cleaned || "PDL 会话"}.md`;
}

export function conversationMarkdown(data: ConversationExportData) {
  const lines = [
    `# ${data.title || "PDL 会话"}`,
    "",
    `创建时间：${data.created_at}`,
    ""
  ];
  for (const message of data.messages) {
    lines.push(
      message.role === "user" ? "## 你" : "## 助手",
      "",
      message.content,
      ""
    );
    if (message.citations.length) {
      lines.push("### 来源", "");
      for (const citation of message.citations) {
        const path = citation.heading_path.length
          ? `（${citation.heading_path.join(" / ")}）`
          : "";
        lines.push(
          `[${citation.ordinal}] ${citation.filename}${path}`,
          "",
          `> ${citation.snippet}`,
          ""
        );
      }
    }
  }
  return lines.join("\n").trimEnd() + "\n";
}

export function downloadConversationMarkdown(data: ConversationExportData) {
  const blob = new Blob([conversationMarkdown(data)], {
    type: "text/markdown;charset=utf-8"
  });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = safeConversationFilename(data.title);
  link.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  return link.download;
}

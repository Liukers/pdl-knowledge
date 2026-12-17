import { http } from "@/utils/http";
import { formatToken, getToken } from "@/utils/auth";

export interface ChatMessage {
  id?: string;
  role: string;
  content: string;
  outcome?: string;
  authorized_kb_ids?: string[];
}
export interface Conversation {
  id: string;
  title: string;
}
export interface ConversationExportCitation {
  id: string;
  ordinal: number;
  kb_id: string;
  filename: string;
  heading_path: string[];
  snippet: string;
}
export interface ConversationExportMessage {
  id: string;
  role: string;
  content: string;
  created_at: string;
  citations: ConversationExportCitation[];
}
export interface ConversationExportData {
  id: string;
  title: string;
  created_at: string;
  messages: ConversationExportMessage[];
}
export interface CitationItem {
  id: string;
  chunk_id: string;
  ordinal: number;
  snippet: string;
}
export interface CitationDetail {
  id?: string;
  document_id?: string;
  document_version?: number;
  accessible: boolean;
  reason?: string;
  filename?: string;
  heading_path?: string[];
  snippet?: string;
  content?: string;
  current_version?: number;
}
export const listConversations = () =>
  http.request<{ items: Conversation[] }>("get", "/v1/conversations");
export const createConversation = (title = "新会话") =>
  http.request<Conversation>("post", "/v1/conversations", { data: { title } });
export const getMessages = (id: string) =>
  http.request<{ items: ChatMessage[] }>(
    "get",
    `/v1/conversations/${id}/messages`
  );
export const exportConversation = (id: string) =>
  http.request<ConversationExportData>("get", `/v1/conversations/${id}/export`);
export const getCitation = (id: string) =>
  http.request<CitationDetail>("get", `/v1/citations/${id}`);
export const putMessageFeedback = (
  id: string,
  value: "helpful" | "not_helpful"
) =>
  http.request<{ message_id: string; value: string }>(
    "put",
    `/v1/messages/${id}/feedback`,
    { data: { value } }
  );

export async function streamChat(
  request: any,
  handlers: Record<string, (data: any) => void>,
  signal: AbortSignal
) {
  const token = getToken()?.accessToken;
  const response = await fetch("/api/v1/chat/completions", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Authorization: formatToken(token || "")
    },
    body: JSON.stringify(request),
    signal
  });
  if (!response.ok) {
    const body = await response.json();
    const error = new Error(body.message || "问答失败") as Error & {
      requestId?: string;
    };
    error.requestId = body.request_id;
    throw error;
  }
  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });
    let boundary;
    while ((boundary = buffer.indexOf("\n\n")) >= 0) {
      const raw = buffer.slice(0, boundary);
      buffer = buffer.slice(boundary + 2);
      const event = raw.match(/event: (.+)/)?.[1];
      const data = raw.match(/data: (.+)/)?.[1];
      if (event && data && handlers[event]) handlers[event](JSON.parse(data));
    }
  }
}

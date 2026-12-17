import { http } from "@/utils/http";

export interface EvaluationDataset {
  id: string;
  kb_id: string;
  document_id: string;
  version: string;
  content_sha256: string;
  case_count: number;
  created_at: string;
}
export interface EvaluationRun {
  id: string;
  dataset_id: string;
  status: string;
  config_snapshot: Record<string, any>;
  metrics: Record<string, number>;
  progress: Record<string, number>;
  request_id: string;
  created_at: string;
  completed_at?: string;
  results?: EvaluationResult[];
}
export interface EvaluationResult {
  case_id: string;
  question: string;
  status: string;
  hit?: boolean;
  outcome?: string;
  citation_correct?: boolean;
  top_chunk_ids: string[];
  latency_ms?: number;
  first_token_latency_ms?: number;
  prompt_tokens?: number;
  completion_tokens?: number;
  embedding_tokens?: number;
  error?: string;
}
export interface AuditLog {
  id: number;
  user_id: number;
  user_hash: string;
  action: string;
  object_type: string;
  object_id: string;
  result: string;
  debug: boolean;
  request_id: string;
  created_at: string;
}
export interface MessageMetric {
  message_id: string;
  request_id: string;
  user_hash: string;
  model: string;
  candidate_count?: number;
  context_chunk_count?: number;
  outcome: string;
  prompt_tokens?: number;
  completion_tokens?: number;
  first_token_latency_ms?: number;
  latency_ms?: number;
  feedback?: string;
  created_at: string;
}

export interface FeedbackItem {
  message_id: string;
  request_id: string;
  question: string;
  model: string;
  value: string;
  status: "pending" | "added";
  dataset_id?: string;
  dataset_version?: string;
  case_id?: string;
  created_at: string;
}
export interface FeedbackCitation {
  id: string;
  ordinal: number;
  accessible: boolean;
  snippet: string;
  document_id?: string;
  kb_id?: string;
  filename?: string;
  heading_path?: string[];
  content?: string;
}
export interface FeedbackDetail {
  message_id: string;
  request_id: string;
  user_id: number;
  value: string;
  question: string;
  answer: string;
  outcome: string;
  model: string;
  authorized_kb_ids: string[];
  citations: FeedbackCitation[];
  link?: {
    dataset_id: string;
    dataset_version: string;
    case_id: string;
  };
}
export interface UsageProvider {
  provider: string;
  model: string;
  chat_input_tokens: number;
  chat_output_tokens: number;
  embedding_tokens: number;
  missing_chat_fields: number;
  missing_embedding_fields: number;
  requests: number;
  complete: boolean;
}
export interface UsageReport {
  month: string;
  month_start: string;
  generated_at: string;
  documents: { total: number; by_status: Record<string, number> };
  storage: {
    document_versions: number;
    original_bytes: number;
    missing_document_sizes: number;
    postgres_bytes: number;
    disk: {
      path: string;
      total_bytes: number;
      used_bytes: number;
      free_bytes: number;
    };
  };
  providers: UsageProvider[];
  debug: {
    operations: number;
    embedding_tokens: number;
    missing_embedding_fields: number;
    complete: boolean;
  };
}
export const getUsageReport = () =>
  http.request<UsageReport>("get", "/v1/observability/usage");

export const listFeedback = (params: Record<string, any>) =>
  http.request<{ items: FeedbackItem[]; total: number }>(
    "get",
    "/v1/feedback",
    {
      params
    }
  );
export const getFeedback = (id: string) =>
  http.request<FeedbackDetail>("get", `/v1/feedback/${id}`);
export const addFeedbackGolden = (
  id: string,
  data: {
    dataset_id: string;
    version: string;
    answerable: boolean;
    document_id?: string;
    source_text?: string;
    heading_path?: string[];
  }
) =>
  http.request<{
    dataset_id: string;
    dataset_version: string;
    case_id: string;
    duplicate: boolean;
  }>("post", `/v1/feedback/${id}/golden`, { data });

export const listEvaluationDatasets = (kbID = "") =>
  http.request<{ items: EvaluationDataset[] }>(
    "get",
    "/v1/evaluation-datasets",
    { params: kbID ? { kb_id: kbID } : {} }
  );
export const importEvaluationDataset = (data: {
  kb_id: string;
  document_id: string;
  version: string;
  cases: Record<string, any>[];
}) =>
  http.request<EvaluationDataset>("post", "/v1/evaluation-datasets", { data });
export const listEvaluations = () =>
  http.request<{ items: EvaluationRun[] }>("get", "/v1/evaluations");
export const createEvaluation = (datasetID: string) =>
  http.request<EvaluationRun>("post", "/v1/evaluations", {
    data: { dataset_id: datasetID }
  });
export const getEvaluation = (id: string) =>
  http.request<EvaluationRun>("get", `/v1/evaluations/${id}`);
export const exportEvaluation = (id: string) =>
  http.request<Blob>("get", `/v1/evaluations/${id}/export`, {
    responseType: "blob"
  });
export const exportEvaluationMarkdown = (id: string) =>
  http.request<Blob>("get", `/v1/evaluations/${id}/export/markdown`, {
    responseType: "blob"
  });
export const listAuditLogs = (params: Record<string, any>) =>
  http.request<{ items: AuditLog[]; total: number }>("get", "/v1/audit-logs", {
    params
  });
export const listMessageMetrics = (params: Record<string, any>) =>
  http.request<{ items: MessageMetric[] }>(
    "get",
    "/v1/observability/messages",
    {
      params
    }
  );

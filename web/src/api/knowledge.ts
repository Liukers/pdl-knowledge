import { http } from "@/utils/http";

export type KnowledgeRole = "system_admin" | "kb_admin" | "editor" | "reader";
export interface KnowledgeBase {
  id: string;
  name: string;
  description: string;
  refuse_message: string;
  refuse_guide: string;
  status: string;
  role: KnowledgeRole;
  created_by: number;
  created_at: string;
  updated_at: string;
}
export interface KnowledgePage {
  items: KnowledgeBase[];
  total: number;
  page: number;
  page_size: number;
}
export interface KBMember {
  user_id: number | null;
  username: string;
  nickname: string;
  role: "kb_admin" | "editor" | "reader";
}
export interface DocumentInfo {
  id: string;
  kb_id: string;
  filename: string;
  status: string;
  enabled: boolean;
  current_version?: number;
  latest_version?: number;
  latest_status?: string;
  latest_filename?: string;
  failure_reason?: string;
}
export interface UploadResult {
  document_id: string;
  document_version_id: string;
  job_id: string;
  status: string;
}
export interface DocumentParsingVersion {
  version: number;
  status: string;
  filename: string;
}
export interface DocumentParsingChunk {
  chunk_index: number;
  heading_path: string[];
  token_count: number;
  character_count: number;
  content: string;
}
export interface DocumentParsingResult {
  document_id: string;
  version: number;
  current_version: number | null;
  filename: string;
  status: string;
  parser: string;
  chunker_version: string;
  failure_reason: string | null;
  parsed_text: string | null;
  versions: DocumentParsingVersion[];
  chunks: DocumentParsingChunk[];
}
export interface RetrievalCandidate {
  rank: number;
  chunk_id: string;
  document_id: string;
  document_name: string;
  document_version_id: string;
  heading_path: string[];
  content: string;
  token_count: number;
  similarity: number;
  below_threshold: boolean;
  duplicate: boolean;
  selected: boolean;
  context_rank?: number;
}
export interface RetrievalTestResult {
  debug: true;
  question: string;
  threshold: number;
  candidate_limit: number;
  top_k: number;
  candidate_count: number;
  selected_count: number;
  embedding_space: {
    id: string;
    provider: string;
    model: string;
    generation: number;
  };
  candidates: RetrievalCandidate[];
  request_id: string;
}

export const listKnowledgeBases = (params: {
  page: number;
  page_size: number;
  search?: string;
}) => http.request<KnowledgePage>("get", "/v1/knowledge-bases", { params });
export const createKnowledgeBase = (data: {
  name: string;
  description: string;
}) => http.request<KnowledgeBase>("post", "/v1/knowledge-bases", { data });
export const getKnowledgeBase = (id: string) =>
  http.request<KnowledgeBase>("get", `/v1/knowledge-bases/${id}`);
export const runRetrievalTest = (id: string, question: string) =>
  http.request<RetrievalTestResult>(
    "post",
    `/v1/knowledge-bases/${id}/retrieval-test`,
    { data: { question } }
  );
export const updateKnowledgeBase = (
  id: string,
  data: {
    name?: string;
    description?: string;
    refuse_message?: string;
    refuse_guide?: string;
  }
) =>
  http.request<KnowledgeBase>("patch", `/v1/knowledge-bases/${id}`, { data });
export const deleteKnowledgeBase = (id: string) =>
  http.request(`delete`, `/v1/knowledge-bases/${id}`);
export const getMembers = (id: string) =>
  http.request<{ items: KBMember[] }>(
    "get",
    `/v1/knowledge-bases/${id}/members`
  );
export const saveMembers = (id: string, members: KBMember[]) =>
  http.request<{ items: KBMember[] }>(
    "put",
    `/v1/knowledge-bases/${id}/members`,
    { data: { members } }
  );
export const listDocuments = (id: string) =>
  http.request<{ items: DocumentInfo[] }>(
    "get",
    `/v1/knowledge-bases/${id}/documents`
  );
export const uploadDocument = (id: string, file: File, key: string) => {
  const data = new FormData();
  data.append("file", file);
  return http.request<UploadResult>(
    "post",
    `/v1/knowledge-bases/${id}/documents`,
    {
      data,
      headers: { "Idempotency-Key": key, "Content-Type": "multipart/form-data" }
    }
  );
};
export const getDocumentOriginal = (
  id: string,
  download = false,
  version?: number
) =>
  http.request<Blob>("get", `/v1/documents/${id}/original`, {
    params: {
      ...(download ? { download: 1 } : {}),
      ...(version ? { version } : {})
    },
    responseType: "blob"
  });
export const getDocumentParsing = (id: string, version?: number) =>
  http.request<DocumentParsingResult>("get", `/v1/documents/${id}/parsing`, {
    params: version ? { version } : {}
  });
export const uploadDocumentVersion = (id: string, file: File, key: string) => {
  const data = new FormData();
  data.append("file", file);
  return http.request<UploadResult>("post", `/v1/documents/${id}/versions`, {
    data,
    headers: { "Idempotency-Key": key, "Content-Type": "multipart/form-data" }
  });
};
export const reindexDocument = (id: string) =>
  http.request("post", `/v1/documents/${id}/reindex`);
export const setDocumentEnabled = (id: string, enabled: boolean) =>
  http.request("patch", `/v1/documents/${id}/enabled`, { data: { enabled } });
export const deleteDocument = (id: string) =>
  http.request("delete", `/v1/documents/${id}`);

export const PDL_ROLES = [
  "system_admin",
  "kb_admin",
  "editor",
  "reader",
  "guest"
] as const;

export const PDL_DOCUMENT_STATES = [
  "uploaded",
  "queued",
  "parsing",
  "chunking",
  "embedding",
  "indexing",
  "ready",
  "failed"
] as const;

export const PDL_MESSAGE_OUTCOMES = [
  "answered",
  "no_evidence",
  "cancelled",
  "failed"
] as const;

export const PDL_SSE_EVENTS = [
  "meta",
  "token",
  "citations",
  "done",
  "error"
] as const;

export const PDL_ERROR_HTTP = {
  UNAUTHORIZED: 401,
  FORBIDDEN: 403,
  NOT_FOUND: 404,
  VALIDATION_FAILED: 400,
  UPLOAD_REJECTED: 400,
  PROVIDER_NOT_CONFIGURED: 503,
  PROVIDER_ERROR: 502,
  INTERNAL: 500
} as const;

export interface PDLErrorBody {
  code: keyof typeof PDL_ERROR_HTTP;
  message: string;
  request_id: string;
}

export interface PDLPagination<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

package aiclient

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"net/http"
)

type DocumentRegistrationRequest struct {
	ID             string `json:"id"`
	KBID           string `json:"kb_id"`
	ObjectKey      string `json:"object_key"`
	Filename       string `json:"filename"`
	MimeType       string `json:"mime_type"`
	ContentHash    string `json:"content_hash"`
	SizeBytes      int    `json:"size_bytes"`
	IdempotencyKey string `json:"idempotency_key"`
}

type DocumentRegistrationResponse struct {
	DocumentID        string `json:"document_id"`
	DocumentVersionID string `json:"document_version_id"`
	JobID             string `json:"job_id"`
	Status            string `json:"status"`
	Version           int    `json:"version"`
	RequestID         string `json:"request_id"`
}

func (c *Client) RegisterDocument(ctx context.Context, requestID string, input DocumentRegistrationRequest) (*DocumentRegistrationResponse, error) {
	body, err := json.Marshal(input)
	if err != nil {
		return nil, err
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, c.baseURL+"/internal/documents", bytes.NewReader(body))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-Service-Token", c.token)
	req.Header.Set("X-Request-ID", requestID)
	req.Header.Set("Idempotency-Key", input.IdempotencyKey)
	resp, err := c.httpClient.Do(req)
	if err != nil {
		return nil, fmt.Errorf("调用 AI 文档登记失败: %w", err)
	}
	defer resp.Body.Close()
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		var failure struct {
			Code    string `json:"code"`
			Message string `json:"message"`
		}
		_ = json.NewDecoder(resp.Body).Decode(&failure)
		if failure.Code == "" {
			failure.Code = "INTERNAL"
			failure.Message = "AI 文档登记失败"
		}
		return nil, &Error{StatusCode: resp.StatusCode, Code: failure.Code, Message: failure.Message}
	}
	if resp.Header.Get("X-Request-ID") != requestID {
		return nil, fmt.Errorf("AI 文档响应 request_id 不一致")
	}
	var result DocumentRegistrationResponse
	if err := json.NewDecoder(resp.Body).Decode(&result); err != nil {
		return nil, err
	}
	return &result, nil
}

type DocumentVersionRequest struct {
	ObjectKey      string `json:"object_key"`
	Filename       string `json:"filename"`
	MimeType       string `json:"mime_type"`
	ContentHash    string `json:"content_hash"`
	SizeBytes      int    `json:"size_bytes"`
	IdempotencyKey string `json:"idempotency_key"`
}

func (c *Client) CreateDocumentVersion(ctx context.Context, documentID, requestID string, input DocumentVersionRequest) (*DocumentRegistrationResponse, error) {
	var result DocumentRegistrationResponse
	err := c.doJSON(ctx, http.MethodPost, "/internal/documents/"+documentID+"/versions", requestID, input, &result)
	return &result, err
}

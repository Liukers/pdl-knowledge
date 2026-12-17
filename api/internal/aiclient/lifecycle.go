package aiclient

import (
	"bytes"
	"context"
	"encoding/base64"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"strconv"
)

type DocumentInfo struct {
	ID             string  `json:"id"`
	KBID           string  `json:"kb_id"`
	ObjectKey      string  `json:"object_key"`
	Filename       string  `json:"filename"`
	MimeType       string  `json:"mime_type"`
	Status         string  `json:"status"`
	Enabled        bool    `json:"enabled"`
	CurrentVersion *int    `json:"current_version"`
	LatestVersion  *int    `json:"latest_version"`
	LatestStatus   string  `json:"latest_status"`
	LatestFilename string  `json:"latest_filename"`
	FailureReason  *string `json:"failure_reason"`
}

type JobInfo struct {
	JobID             string `json:"job_id"`
	DocumentVersionID string `json:"document_version_id"`
	Status            string `json:"status"`
}

func (c *Client) doJSON(ctx context.Context, method, path, requestID string, input, output any) error {
	var body *bytes.Reader
	if input != nil {
		data, err := json.Marshal(input)
		if err != nil {
			return err
		}
		body = bytes.NewReader(data)
	} else {
		body = bytes.NewReader(nil)
	}
	req, err := http.NewRequestWithContext(ctx, method, c.baseURL+path, body)
	if err != nil {
		return err
	}
	req.Header.Set("X-Service-Token", c.token)
	req.Header.Set("X-Request-ID", requestID)
	if input != nil {
		req.Header.Set("Content-Type", "application/json")
	}
	resp, err := c.httpClient.Do(req)
	if err != nil {
		return fmt.Errorf("AI 生命周期调用失败: %w", err)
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
			failure.Message = "AI 生命周期操作失败"
		}
		return &Error{StatusCode: resp.StatusCode, Code: failure.Code, Message: failure.Message}
	}
	if resp.Header.Get("X-Request-ID") != requestID {
		return fmt.Errorf("AI 响应 request_id 不一致")
	}
	return json.NewDecoder(resp.Body).Decode(output)
}

func (c *Client) Document(ctx context.Context, id, requestID string) (*DocumentInfo, error) {
	var result DocumentInfo
	err := c.doJSON(ctx, http.MethodGet, "/internal/documents/"+id, requestID, nil, &result)
	return &result, err
}

type DocumentParsingVersion struct {
	Version  int    `json:"version"`
	Status   string `json:"status"`
	Filename string `json:"filename"`
}

type DocumentParsingChunk struct {
	ChunkIndex     int      `json:"chunk_index"`
	HeadingPath    []string `json:"heading_path"`
	TokenCount     int      `json:"token_count"`
	CharacterCount int      `json:"character_count"`
	Content        string   `json:"content"`
}

type DocumentParsingResponse struct {
	DocumentID     string                   `json:"document_id"`
	Version        int                      `json:"version"`
	CurrentVersion *int                     `json:"current_version"`
	Filename       string                   `json:"filename"`
	Status         string                   `json:"status"`
	Parser         string                   `json:"parser"`
	ChunkerVersion string                   `json:"chunker_version"`
	FailureReason  *string                  `json:"failure_reason"`
	ParsedText     *string                  `json:"parsed_text"`
	Versions       []DocumentParsingVersion `json:"versions"`
	Chunks         []DocumentParsingChunk   `json:"chunks"`
}

func (c *Client) DocumentParsing(ctx context.Context, id, requestID string, version int) (*DocumentParsingResponse, error) {
	path := "/internal/documents/" + id + "/parsing"
	if version > 0 {
		path += "?version=" + strconv.Itoa(version)
	}
	var result DocumentParsingResponse
	err := c.doJSON(ctx, http.MethodGet, path, requestID, nil, &result)
	return &result, err
}

type DocumentOriginalPayload struct {
	Content  []byte
	Filename string
	MimeType string
	Version  int
}

func (c *Client) DocumentOriginal(ctx context.Context, id, requestID string, version int) (*DocumentOriginalPayload, error) {
	path := c.baseURL + "/internal/documents/" + id + "/original"
	if version > 0 {
		path += "?version=" + strconv.Itoa(version)
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, path, nil)
	if err != nil {
		return nil, err
	}
	req.Header.Set("X-Service-Token", c.token)
	req.Header.Set("X-Request-ID", requestID)
	resp, err := c.httpClient.Do(req)
	if err != nil {
		return nil, fmt.Errorf("AI 原件读取失败: %w", err)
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
			failure.Message = "AI 原件读取失败"
		}
		return nil, &Error{StatusCode: resp.StatusCode, Code: failure.Code, Message: failure.Message}
	}
	if resp.Header.Get("X-Request-ID") != requestID {
		return nil, fmt.Errorf("AI 响应 request_id 不一致")
	}
	content, err := io.ReadAll(io.LimitReader(resp.Body, 21<<20))
	if err != nil {
		return nil, err
	}
	if len(content) > 20<<20 {
		return nil, fmt.Errorf("原件超过读取上限")
	}
	filename := ""
	if encoded := resp.Header.Get("X-Document-Filename"); encoded != "" {
		decoded, decodeErr := base64.StdEncoding.DecodeString(encoded)
		if decodeErr != nil {
			return nil, fmt.Errorf("AI 原件文件名编码无效")
		}
		filename = string(decoded)
	}
	resolvedVersion, _ := strconv.Atoi(resp.Header.Get("X-Document-Version"))
	mimeType := resp.Header.Get("X-Document-Mime-Type")
	if mimeType == "" {
		mimeType = resp.Header.Get("Content-Type")
	}
	return &DocumentOriginalPayload{Content: content, Filename: filename, MimeType: mimeType, Version: resolvedVersion}, nil
}

func (c *Client) Documents(ctx context.Context, kbID, requestID string) (*struct {
	Items []DocumentInfo `json:"items"`
}, error) {
	var result struct {
		Items []DocumentInfo `json:"items"`
	}
	err := c.doJSON(ctx, http.MethodGet, "/internal/knowledge-bases/"+kbID+"/documents", requestID, nil, &result)
	return &result, err
}

func (c *Client) Reindex(ctx context.Context, id, requestID string) (*JobInfo, error) {
	var result JobInfo
	err := c.doJSON(ctx, http.MethodPost, "/internal/documents/"+id+"/reindex", requestID, nil, &result)
	return &result, err
}

func (c *Client) SetEnabled(ctx context.Context, id, requestID string, enabled bool) error {
	var result any
	return c.doJSON(ctx, http.MethodPatch, "/internal/documents/"+id+"/enabled", requestID, map[string]bool{"enabled": enabled}, &result)
}

func (c *Client) DeleteDocument(ctx context.Context, id, requestID string) (map[string]any, error) {
	var result map[string]any
	err := c.doJSON(ctx, http.MethodDelete, "/internal/documents/"+id, requestID, nil, &result)
	return result, err
}

func (c *Client) DeleteKnowledgeBase(ctx context.Context, kbID, requestID string) error {
	var result any
	return c.doJSON(ctx, http.MethodDelete, "/internal/knowledge-bases/"+kbID, requestID, nil, &result)
}

package aiclient

import (
	"context"
	"encoding/json"
	"fmt"
	"net/http"
	"strings"
	"time"
)

type HealthResponse struct {
	Status    string            `json:"status"`
	Checks    map[string]string `json:"checks"`
	RequestID string            `json:"request_id"`
}

type Error struct {
	StatusCode int
	Code       string
	Message    string
}

func (e *Error) Error() string {
	return fmt.Sprintf("AI 服务返回 HTTP %d: %s", e.StatusCode, e.Code)
}

type Client struct {
	baseURL    string
	token      string
	httpClient *http.Client
}

func New(baseURL, token string) *Client {
	return &Client{
		baseURL:    strings.TrimRight(baseURL, "/"),
		token:      token,
		httpClient: &http.Client{Timeout: 5 * time.Second},
	}
}

func (c *Client) ProviderStatus(ctx context.Context, requestID string) (map[string]any, error) {
	var result map[string]any
	err := c.doJSON(ctx, http.MethodGet, "/internal/providers/status", requestID, nil, &result)
	return result, err
}

func (c *Client) Health(ctx context.Context, requestID string) (*HealthResponse, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, c.baseURL+"/internal/health/ready", nil)
	if err != nil {
		return nil, fmt.Errorf("创建 AI 健康请求失败: %w", err)
	}
	req.Header.Set("X-Service-Token", c.token)
	req.Header.Set("X-Request-ID", requestID)
	resp, err := c.httpClient.Do(req)
	if err != nil {
		return nil, fmt.Errorf("调用 AI 健康接口失败: %w", err)
	}
	defer resp.Body.Close()
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		var body struct {
			Code    string `json:"code"`
			Message string `json:"message"`
		}
		_ = json.NewDecoder(resp.Body).Decode(&body)
		if body.Code == "" {
			body.Code = "INTERNAL"
			body.Message = "AI 服务暂不可用"
		}
		return nil, &Error{StatusCode: resp.StatusCode, Code: body.Code, Message: body.Message}
	}
	if resp.Header.Get("X-Request-ID") != requestID {
		return nil, fmt.Errorf("AI 响应 request_id 不一致")
	}
	var body HealthResponse
	if err := json.NewDecoder(resp.Body).Decode(&body); err != nil {
		return nil, fmt.Errorf("解析 AI 健康响应失败: %w", err)
	}
	return &body, nil
}

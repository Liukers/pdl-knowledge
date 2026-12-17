package aiclient

import (
	"context"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/url"
)

func (c *Client) PutFeedback(ctx context.Context, messageID, requestID string, userID uint, value string) (map[string]any, error) {
	var result map[string]any
	err := c.doJSON(ctx, http.MethodPut, "/internal/messages/"+messageID+"/feedback", requestID, map[string]any{"user_id": userID, "value": value}, &result)
	return result, err
}

func (c *Client) FeedbackList(ctx context.Context, requestID string, query url.Values) (map[string]any, error) {
	var result map[string]any
	err := c.doJSON(ctx, http.MethodGet, "/internal/feedback?"+query.Encode(), requestID, nil, &result)
	return result, err
}

func (c *Client) FeedbackDetail(ctx context.Context, messageID, requestID string) (map[string]any, error) {
	var result map[string]any
	err := c.doJSON(ctx, http.MethodGet, "/internal/feedback/"+messageID, requestID, nil, &result)
	return result, err
}

func (c *Client) AddFeedbackGolden(ctx context.Context, messageID, requestID string, input map[string]any) (map[string]any, error) {
	var result map[string]any
	err := c.doJSON(ctx, http.MethodPost, "/internal/feedback/"+messageID+"/golden", requestID, input, &result)
	return result, err
}

func (c *Client) MessageMetrics(ctx context.Context, requestID string, query url.Values) (map[string]any, error) {
	var result map[string]any
	err := c.doJSON(ctx, http.MethodGet, "/internal/observability/messages?"+query.Encode(), requestID, nil, &result)
	return result, err
}

func (c *Client) UsageReport(ctx context.Context, requestID string) (map[string]any, error) {
	var result map[string]any
	err := c.doJSON(ctx, http.MethodGet, "/internal/observability/usage", requestID, nil, &result)
	return result, err
}

func (c *Client) ImportEvaluationDataset(ctx context.Context, requestID string, input map[string]any) (map[string]any, error) {
	var result map[string]any
	err := c.doJSON(ctx, http.MethodPost, "/internal/evaluation-datasets", requestID, input, &result)
	return result, err
}

func (c *Client) EvaluationDatasets(ctx context.Context, requestID string, query url.Values) (map[string]any, error) {
	var result map[string]any
	err := c.doJSON(ctx, http.MethodGet, "/internal/evaluation-datasets?"+query.Encode(), requestID, nil, &result)
	return result, err
}

func (c *Client) CreateEvaluation(ctx context.Context, requestID string, input map[string]any) (map[string]any, error) {
	var result map[string]any
	err := c.doJSON(ctx, http.MethodPost, "/internal/evaluations", requestID, input, &result)
	return result, err
}

func (c *Client) Evaluations(ctx context.Context, requestID string) (map[string]any, error) {
	var result map[string]any
	err := c.doJSON(ctx, http.MethodGet, "/internal/evaluations", requestID, nil, &result)
	return result, err
}

func (c *Client) Evaluation(ctx context.Context, id, requestID string) (map[string]any, error) {
	var result map[string]any
	err := c.doJSON(ctx, http.MethodGet, "/internal/evaluations/"+id, requestID, nil, &result)
	return result, err
}

func (c *Client) EvaluationMarkdown(ctx context.Context, id, requestID string) ([]byte, error) {
	req, err := http.NewRequestWithContext(ctx, http.MethodGet, c.baseURL+"/internal/evaluations/"+id+"/export/markdown", nil)
	if err != nil {
		return nil, err
	}
	req.Header.Set("X-Service-Token", c.token)
	req.Header.Set("X-Request-ID", requestID)
	resp, err := c.httpClient.Do(req)
	if err != nil {
		return nil, fmt.Errorf("AI Markdown 报告读取失败: %w", err)
	}
	defer resp.Body.Close()
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		var failure struct {
			Code    string `json:"code"`
			Message string `json:"message"`
		}
		_ = json.NewDecoder(resp.Body).Decode(&failure)
		return nil, &Error{StatusCode: resp.StatusCode, Code: failure.Code, Message: failure.Message}
	}
	if resp.Header.Get("X-Request-ID") != requestID {
		return nil, fmt.Errorf("AI Markdown 响应 request_id 不一致")
	}
	content, err := io.ReadAll(io.LimitReader(resp.Body, 10<<20+1))
	if err != nil {
		return nil, err
	}
	if len(content) > 10<<20 {
		return nil, fmt.Errorf("Markdown 报告超过读取上限")
	}
	return content, nil
}

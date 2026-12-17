package aiclient

import (
	"bytes"
	"context"
	"encoding/json"
	"fmt"
	"net/http"
)

type RefusalConfig struct {
	Message string `json:"message"`
	Guide   string `json:"guide"`
}

type ChatRequest struct {
	ConversationID     string         `json:"conversation_id"`
	UserID             uint           `json:"user_id"`
	Question           string         `json:"question"`
	AuthorizedKBIDs    []string       `json:"authorized_kb_ids"`
	AssistantMessageID string         `json:"assistant_message_id"`
	Refusal            *RefusalConfig `json:"refusal,omitempty"`
}

func (c *Client) StreamChat(ctx context.Context, requestID string, input ChatRequest) (*http.Response, error) {
	body, err := json.Marshal(input)
	if err != nil {
		return nil, err
	}
	req, err := http.NewRequestWithContext(ctx, http.MethodPost, c.baseURL+"/internal/chat", bytes.NewReader(body))
	if err != nil {
		return nil, err
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-Service-Token", c.token)
	req.Header.Set("X-Request-ID", requestID)
	client := &http.Client{}
	resp, err := client.Do(req)
	if err != nil {
		return nil, fmt.Errorf("AI 流式问答失败: %w", err)
	}
	if resp.StatusCode != http.StatusOK {
		defer resp.Body.Close()
		var failure struct {
			Code    string `json:"code"`
			Message string `json:"message"`
		}
		_ = json.NewDecoder(resp.Body).Decode(&failure)
		return nil, &Error{StatusCode: resp.StatusCode, Code: failure.Code, Message: failure.Message}
	}
	if resp.Header.Get("X-Request-ID") != requestID {
		resp.Body.Close()
		return nil, fmt.Errorf("AI 流式响应 request_id 不一致")
	}
	return resp, nil
}

func (c *Client) CancelChat(ctx context.Context, assistantMessageID string, userID uint, requestID string) error {
	var result any
	return c.doJSON(ctx, http.MethodPost, "/internal/chat/cancel", requestID, map[string]any{"assistant_message_id": assistantMessageID, "user_id": userID}, &result)
}

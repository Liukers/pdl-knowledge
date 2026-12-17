package aiclient

import (
	"context"
	"fmt"
	"net/http"
)

type ConversationInfo struct {
	ID     string `json:"id"`
	UserID uint   `json:"user_id"`
	Title  string `json:"title"`
}

func (c *Client) CreateConversation(ctx context.Context, userID uint, title, requestID string) (*ConversationInfo, error) {
	var result ConversationInfo
	err := c.doJSON(ctx, http.MethodPost, "/internal/conversations", requestID, map[string]any{"user_id": userID, "title": title}, &result)
	return &result, err
}

func (c *Client) Conversations(ctx context.Context, userID uint, requestID string) (map[string]any, error) {
	var result map[string]any
	err := c.doJSON(ctx, http.MethodGet, fmt.Sprintf("/internal/conversations?user_id=%d", userID), requestID, nil, &result)
	return result, err
}

func (c *Client) Conversation(ctx context.Context, id, requestID string) (*ConversationInfo, error) {
	var result ConversationInfo
	err := c.doJSON(ctx, http.MethodGet, "/internal/conversations/"+id, requestID, nil, &result)
	return &result, err
}

func (c *Client) Messages(ctx context.Context, id string, userID uint, requestID string) (map[string]any, error) {
	var result map[string]any
	err := c.doJSON(ctx, http.MethodGet, fmt.Sprintf("/internal/conversations/%s/messages?user_id=%d", id, userID), requestID, nil, &result)
	return result, err
}

type ConversationCitationExport struct {
	ID          string   `json:"id"`
	Ordinal     int      `json:"ordinal"`
	KBID        string   `json:"kb_id"`
	Filename    string   `json:"filename"`
	HeadingPath []string `json:"heading_path"`
	Snippet     string   `json:"snippet"`
	Accessible  bool     `json:"accessible"`
}

type ConversationMessageExport struct {
	ID        string                       `json:"id"`
	Role      string                       `json:"role"`
	Content   string                       `json:"content"`
	CreatedAt string                       `json:"created_at"`
	Citations []ConversationCitationExport `json:"citations"`
}

type ConversationExportData struct {
	ID        string                      `json:"id"`
	Title     string                      `json:"title"`
	CreatedAt string                      `json:"created_at"`
	Messages  []ConversationMessageExport `json:"messages"`
}

func (c *Client) ConversationExport(ctx context.Context, id string, userID uint, requestID string) (*ConversationExportData, error) {
	var result ConversationExportData
	err := c.doJSON(ctx, http.MethodGet, fmt.Sprintf("/internal/conversations/%s/export?user_id=%d", id, userID), requestID, nil, &result)
	return &result, err
}

package aiclient

import (
	"context"
	"net/http"
)

type CitationMetadata struct {
	ID         string  `json:"id"`
	UserID     uint    `json:"user_id"`
	KBID       *string `json:"kb_id"`
	Accessible bool    `json:"accessible"`
}

func (c *Client) Citation(ctx context.Context, id, requestID string) (*CitationMetadata, error) {
	var result CitationMetadata
	err := c.doJSON(ctx, http.MethodGet, "/internal/citations/"+id, requestID, nil, &result)
	return &result, err
}
func (c *Client) CitationContent(ctx context.Context, id, requestID string) (map[string]any, error) {
	var result map[string]any
	err := c.doJSON(ctx, http.MethodGet, "/internal/citations/"+id+"/content", requestID, nil, &result)
	return result, err
}

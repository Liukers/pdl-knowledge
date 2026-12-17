package aiclient

import (
	"context"
	"net/http"
)

func (c *Client) RetrievalTest(ctx context.Context, kbID, question, requestID string) (map[string]any, error) {
	var result map[string]any
	err := c.doJSON(ctx, http.MethodPost, "/internal/retrieval-test", requestID, map[string]string{
		"kb_id": kbID, "question": question,
	}, &result)
	return result, err
}

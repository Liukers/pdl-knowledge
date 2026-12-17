package v1

import (
	"context"
	"go-vue-admin/global"
	"go-vue-admin/internal/aiclient"
	"go-vue-admin/internal/contract"
	v1 "go-vue-admin/services/v1"
	"io"
	"net/http"
	"time"

	"github.com/gin-gonic/gin"
)

type ChatApi struct{ service v1.ChatService }
type flushWriter struct {
	writer  io.Writer
	flusher http.Flusher
}

func (w *flushWriter) Write(data []byte) (int, error) {
	n, err := w.writer.Write(data)
	w.flusher.Flush()
	return n, err
}
func (a *ChatApi) Completions(c *gin.Context) {
	var req struct {
		ConversationID string   `json:"conversation_id"`
		Question       string   `json:"question"`
		KBIDs          []string `json:"kb_ids"`
	}
	if err := c.ShouldBindJSON(&req); err != nil {
		contract.WriteError(c, 400, "VALIDATION_FAILED", "请求 JSON 无效")
		return
	}
	c.Set("auditObjectId", req.ConversationID)
	chatRequest, response, err := a.service.Stream(c.Request.Context(), knowledgeUserID(c), req.ConversationID, req.Question, req.KBIDs, c.GetString("requestId"))
	if err != nil {
		lifecycleError(c, err)
		return
	}
	defer response.Body.Close()
	requestContext := c.Request.Context()
	userID := knowledgeUserID(c)
	requestID := c.GetString("requestId")
	go func() {
		<-requestContext.Done()
		ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
		defer cancel()
		_ = aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken).CancelChat(ctx, chatRequest.AssistantMessageID, userID, requestID)
	}()
	c.Header("Content-Type", "text/event-stream")
	c.Header("Cache-Control", "no-cache")
	c.Header("X-Accel-Buffering", "no")
	flusher, ok := c.Writer.(http.Flusher)
	if !ok {
		contract.WriteError(c, 500, "INTERNAL", "流式响应不可用")
		return
	}
	_, _ = io.Copy(&flushWriter{writer: c.Writer, flusher: flusher}, response.Body)
}

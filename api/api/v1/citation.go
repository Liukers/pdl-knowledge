package v1

import (
	"errors"
	"github.com/gin-gonic/gin"
	"github.com/google/uuid"
	"go-vue-admin/global"
	"go-vue-admin/internal/aiclient"
	"go-vue-admin/internal/contract"
	v1 "go-vue-admin/services/v1"
	"net/http"
)

type CitationApi struct{}

func (a *CitationApi) Get(c *gin.Context) {
	id := c.Param("id")
	if _, err := uuid.Parse(id); err != nil {
		contract.WriteError(c, 400, "VALIDATION_FAILED", "引用 ID 格式错误")
		return
	}
	client := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken)
	requestID := c.GetString("requestId")
	metadata, err := client.Citation(c.Request.Context(), id, requestID)
	if err != nil {
		lifecycleError(c, err)
		return
	}
	if metadata.UserID != knowledgeUserID(c) {
		contract.WriteError(c, 403, "FORBIDDEN", "无权读取该引用")
		return
	}
	if !metadata.Accessible || metadata.KBID == nil {
		c.JSON(200, gin.H{"accessible": false, "reason": "来源已不可访问"})
		return
	}
	if _, err := (&v1.KnowledgeService{}).Get(*metadata.KBID, knowledgeUserID(c)); err != nil {
		if errors.Is(err, v1.ErrKnowledgeForbidden) || errors.Is(err, v1.ErrKnowledgeNotFound) {
			c.JSON(200, gin.H{"accessible": false, "reason": "来源已不可访问"})
			return
		}
		lifecycleError(c, err)
		return
	}
	content, err := client.CitationContent(c.Request.Context(), id, requestID)
	if err != nil {
		var upstream *aiclient.Error
		if errors.As(err, &upstream) && upstream.StatusCode == http.StatusNotFound {
			c.JSON(200, gin.H{"accessible": false, "reason": "来源已不可访问"})
			return
		}
		lifecycleError(c, err)
		return
	}
	c.JSON(200, content)
}

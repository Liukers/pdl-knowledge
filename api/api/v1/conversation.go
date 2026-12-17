package v1

import (
	"go-vue-admin/internal/contract"
	v1 "go-vue-admin/services/v1"
	"net/http"

	"github.com/gin-gonic/gin"
	"github.com/google/uuid"
)

type ConversationApi struct{ service v1.ConversationService }

func (a *ConversationApi) Create(c *gin.Context) {
	var req struct {
		Title string `json:"title"`
	}
	_ = c.ShouldBindJSON(&req)
	result, err := a.service.Create(c.Request.Context(), knowledgeUserID(c), req.Title, c.GetString("requestId"))
	if err != nil {
		lifecycleError(c, err)
		return
	}
	c.JSON(http.StatusCreated, result)
}
func (a *ConversationApi) List(c *gin.Context) {
	result, err := a.service.List(c.Request.Context(), knowledgeUserID(c), c.GetString("requestId"))
	if err != nil {
		lifecycleError(c, err)
		return
	}
	c.JSON(200, result)
}
func (a *ConversationApi) Export(c *gin.Context) {
	id := c.Param("id")
	if _, err := uuid.Parse(id); err != nil {
		contract.WriteError(c, 400, "VALIDATION_FAILED", "会话 ID 格式错误")
		return
	}
	result, err := a.service.Export(c.Request.Context(), id, knowledgeUserID(c), c.GetString("requestId"))
	if err != nil {
		lifecycleError(c, err)
		return
	}
	c.JSON(200, result)
}

func (a *ConversationApi) Messages(c *gin.Context) {
	id := c.Param("id")
	if _, err := uuid.Parse(id); err != nil {
		contract.WriteError(c, 400, "VALIDATION_FAILED", "会话 ID 格式错误")
		return
	}
	result, err := a.service.Messages(c.Request.Context(), id, knowledgeUserID(c), c.GetString("requestId"))
	if err != nil {
		lifecycleError(c, err)
		return
	}
	c.JSON(200, result)
}

package v1

import (
	"errors"
	"go-vue-admin/global"
	"go-vue-admin/internal/aiclient"
	"go-vue-admin/internal/contract"
	"net/http"

	"github.com/gin-gonic/gin"
)

type KnowledgeApi struct{}

func (a *KnowledgeApi) ProviderStatus(c *gin.Context) {
	client := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken)
	status, err := client.ProviderStatus(c.Request.Context(), c.GetString("requestId"))
	if err != nil {
		var upstreamError *aiclient.Error
		if errors.As(err, &upstreamError) {
			contract.WriteError(c, upstreamError.StatusCode, upstreamError.Code, upstreamError.Message)
			return
		}
		contract.WriteError(c, http.StatusServiceUnavailable, "INTERNAL", "AI 服务暂不可用")
		return
	}
	c.Header("Cache-Control", "private, no-store")
	c.JSON(http.StatusOK, status)
}

func (a *KnowledgeApi) AIHealth(c *gin.Context) {
	client := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken)
	requestID := c.GetString("requestId")
	health, err := client.Health(c.Request.Context(), requestID)
	if err != nil {
		var upstreamError *aiclient.Error
		if errors.As(err, &upstreamError) {
			contract.WriteError(c, upstreamError.StatusCode, upstreamError.Code, upstreamError.Message)
			return
		}
		contract.WriteError(c, http.StatusServiceUnavailable, "INTERNAL", "AI 服务暂不可用")
		return
	}
	c.JSON(http.StatusOK, health)
}

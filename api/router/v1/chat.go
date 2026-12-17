package v1

import (
	"github.com/gin-gonic/gin"
	v1 "go-vue-admin/api/v1"
	"go-vue-admin/middleware"
)

var chatApi = v1.ApiGroupApp.ChatApi

func InitChatRouter(rg *gin.RouterGroup) {
	router := rg.Group("/chat", middleware.PDLRequestID(), middleware.PDLJWTAuth())
	router.POST("/completions", middleware.PDLAudit("chat.completion", "conversation"), chatApi.Completions)
}

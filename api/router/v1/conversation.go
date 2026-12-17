package v1

import (
	"github.com/gin-gonic/gin"
	v1 "go-vue-admin/api/v1"
	"go-vue-admin/middleware"
)

var conversationApi = v1.ApiGroupApp.ConversationApi

func InitConversationRouter(rg *gin.RouterGroup) {
	router := rg.Group("/conversations", middleware.PDLRequestID(), middleware.PDLJWTAuth())
	router.POST("", conversationApi.Create)
	router.GET("", conversationApi.List)
	router.GET("/:id/messages", conversationApi.Messages)
	router.GET("/:id/export", conversationApi.Export)
}

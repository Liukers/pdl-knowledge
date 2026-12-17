package v1

import (
	v1 "go-vue-admin/api/v1"
	"go-vue-admin/middleware"

	"github.com/gin-gonic/gin"
)

var knowledgeApi = v1.ApiGroupApp.KnowledgeApi

func InitKnowledgeRouter(rg *gin.RouterGroup) {
	router := rg.Group("/knowledge", middleware.PDLRequestID(), middleware.PDLJWTAuth())
	router.GET("/health", knowledgeApi.AIHealth)
}

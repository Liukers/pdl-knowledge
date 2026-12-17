package v1

import (
	v1 "go-vue-admin/api/v1"
	"go-vue-admin/middleware"

	"github.com/gin-gonic/gin"
)

var knowledgeBaseApi = v1.ApiGroupApp.KnowledgeBaseApi

func InitKnowledgeBaseRouter(rg *gin.RouterGroup) {
	router := rg.Group("/knowledge-bases", middleware.PDLRequestID(), middleware.PDLJWTAuth())
	router.GET("", knowledgeBaseApi.List)
	router.POST("", middleware.PDLAudit("knowledge_base.create", "knowledge_base"), knowledgeBaseApi.Create)
	router.GET("/:id", knowledgeBaseApi.Get)
	router.POST("/:id/retrieval-test", middleware.PDLDebugAudit("debug.retrieval_test", "knowledge_base"), knowledgeBaseApi.RetrievalTest)
	router.PATCH("/:id", middleware.PDLAudit("knowledge_base.update", "knowledge_base"), knowledgeBaseApi.Update)
	router.DELETE("/:id", middleware.PDLAudit("knowledge_base.delete", "knowledge_base"), knowledgeBaseApi.Delete)
	router.GET("/:id/members", knowledgeBaseApi.Members)
	router.PUT("/:id/members", middleware.PDLAudit("knowledge_base.members.save", "knowledge_base"), knowledgeBaseApi.SaveMembers)
}

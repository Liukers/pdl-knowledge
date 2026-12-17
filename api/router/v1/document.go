package v1

import (
	v1 "go-vue-admin/api/v1"
	"go-vue-admin/global"
	"go-vue-admin/middleware"

	"github.com/gin-gonic/gin"
)

var documentApi = v1.ApiGroupApp.DocumentApi

func InitDocumentRouter(rg *gin.RouterGroup) {
	uploadLimit := 2
	if global.PDLConfig != nil && global.PDLConfig.UploadMaxConcurrency > 0 {
		uploadLimit = global.PDLConfig.UploadMaxConcurrency
	}
	router := rg.Group("/knowledge-bases", middleware.PDLRequestID(), middleware.PDLJWTAuth())
	router.POST("/:id/documents", middleware.PDLUploadLimit(uploadLimit), middleware.PDLAudit("document.upload", "knowledge_base"), documentApi.Upload)
	router.GET("/:id/documents", documentApi.List)
	documents := rg.Group("/documents", middleware.PDLRequestID(), middleware.PDLJWTAuth())
	documents.GET("/:documentId/original", documentApi.Original)
	documents.GET("/:documentId/parsing", documentApi.Parsing)
	documents.POST("/:documentId/versions", middleware.PDLUploadLimit(uploadLimit), middleware.PDLAudit("document.version.upload", "document"), documentApi.UploadVersion)
	documents.POST("/:documentId/reindex", middleware.PDLAudit("document.reindex", "document"), documentApi.Reindex)
	documents.PATCH("/:documentId/enabled", middleware.PDLAudit("document.enabled", "document"), documentApi.Enabled)
	documents.DELETE("/:documentId", middleware.PDLAudit("document.delete", "document"), documentApi.Delete)
}

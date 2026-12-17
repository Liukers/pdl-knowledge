package v1

import (
	v1 "go-vue-admin/api/v1"
	"go-vue-admin/middleware"

	"github.com/gin-gonic/gin"
)

var evaluationApi = v1.ApiGroupApp.EvaluationApi
var observabilityApi = v1.ApiGroupApp.ObservabilityApi
var feedbackApi = v1.ApiGroupApp.FeedbackApi
var auditApi = v1.ApiGroupApp.AuditApi

func InitObservabilityRouter(rg *gin.RouterGroup) {
	datasets := rg.Group("/evaluation-datasets", middleware.PDLRequestID(), middleware.PDLJWTAuth())
	datasets.GET("", evaluationApi.Datasets)
	datasets.POST("", middleware.PDLAudit("evaluation_dataset.import", "evaluation_dataset"), evaluationApi.ImportDataset)

	evaluations := rg.Group("/evaluations", middleware.PDLRequestID(), middleware.PDLJWTAuth())
	evaluations.GET("", evaluationApi.List)
	evaluations.POST("", middleware.PDLAudit("evaluation.create", "evaluation_run"), evaluationApi.Create)
	evaluations.GET("/:id", evaluationApi.Get)
	evaluations.GET("/:id/export", evaluationApi.Export)
	evaluations.GET("/:id/export/markdown", evaluationApi.ExportMarkdown)

	observability := rg.Group("/observability", middleware.PDLRequestID(), middleware.PDLJWTAuth())
	observability.GET("/messages", observabilityApi.Messages)
	observability.GET("/usage", observabilityApi.Usage)

	feedback := rg.Group("/feedback", middleware.PDLRequestID(), middleware.PDLJWTAuth())
	feedback.GET("", feedbackApi.List)
	feedback.GET("/:id", feedbackApi.Detail)
	feedback.POST("/:id/golden", middleware.PDLAudit("feedback.golden.add", "message"), feedbackApi.Golden)

	messages := rg.Group("/messages", middleware.PDLRequestID(), middleware.PDLJWTAuth())
	messages.PUT("/:id/feedback", middleware.PDLAudit("message.feedback", "message"), feedbackApi.Update)

	audit := rg.Group("/audit-logs", middleware.PDLRequestID(), middleware.PDLJWTAuth())
	audit.GET("", auditApi.List)
}

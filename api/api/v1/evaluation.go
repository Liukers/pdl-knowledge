package v1

import (
	"errors"
	"go-vue-admin/global"
	"go-vue-admin/internal/aiclient"
	"go-vue-admin/internal/contract"
	v1 "go-vue-admin/services/v1"
	"net/http"

	"github.com/gin-gonic/gin"
	"github.com/google/uuid"
)

type EvaluationApi struct{}
type ObservabilityApi struct{}
type FeedbackApi struct{}

func requireSystemAdmin(c *gin.Context) bool {
	admin, err := (&v1.KnowledgeService{}).IsAdmin(knowledgeUserID(c))
	if err != nil {
		contract.WriteError(c, http.StatusInternalServerError, "INTERNAL", "管理员权限检查失败")
		return false
	}
	if !admin {
		contract.WriteError(c, http.StatusForbidden, "FORBIDDEN", "仅系统管理员可操作")
		return false
	}
	return true
}

func writeAIResult(c *gin.Context, result map[string]any, err error) {
	if err != nil {
		lifecycleError(c, err)
		return
	}
	c.JSON(http.StatusOK, result)
}

func (a *EvaluationApi) ImportDataset(c *gin.Context) {
	if !requireSystemAdmin(c) {
		return
	}
	var input map[string]any
	if err := c.ShouldBindJSON(&input); err != nil {
		contract.WriteError(c, http.StatusBadRequest, "VALIDATION_FAILED", "数据集 JSON 无效")
		return
	}
	input["user_id"] = knowledgeUserID(c)
	result, err := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken).ImportEvaluationDataset(c.Request.Context(), c.GetString("requestId"), input)
	writeAIResult(c, result, err)
}

func (a *EvaluationApi) Datasets(c *gin.Context) {
	if !requireSystemAdmin(c) {
		return
	}
	result, err := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken).EvaluationDatasets(c.Request.Context(), c.GetString("requestId"), c.Request.URL.Query())
	writeAIResult(c, result, err)
}

func (a *EvaluationApi) Create(c *gin.Context) {
	if !requireSystemAdmin(c) {
		return
	}
	var input map[string]any
	if err := c.ShouldBindJSON(&input); err != nil {
		contract.WriteError(c, http.StatusBadRequest, "VALIDATION_FAILED", "评测参数无效")
		return
	}
	input["user_id"] = knowledgeUserID(c)
	result, err := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken).CreateEvaluation(c.Request.Context(), c.GetString("requestId"), input)
	if err == nil {
		c.Set("auditObjectId", result["id"])
	}
	writeAIResult(c, result, err)
}

func (a *EvaluationApi) List(c *gin.Context) {
	if !requireSystemAdmin(c) {
		return
	}
	result, err := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken).Evaluations(c.Request.Context(), c.GetString("requestId"))
	writeAIResult(c, result, err)
}

func (a *EvaluationApi) Get(c *gin.Context) {
	if !requireSystemAdmin(c) {
		return
	}
	if _, err := uuid.Parse(c.Param("id")); err != nil {
		contract.WriteError(c, http.StatusBadRequest, "VALIDATION_FAILED", "评测 ID 无效")
		return
	}
	result, err := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken).Evaluation(c.Request.Context(), c.Param("id"), c.GetString("requestId"))
	writeAIResult(c, result, err)
}

func (a *EvaluationApi) Export(c *gin.Context) {
	if !requireSystemAdmin(c) {
		return
	}
	if _, err := uuid.Parse(c.Param("id")); err != nil {
		contract.WriteError(c, http.StatusBadRequest, "VALIDATION_FAILED", "评测 ID 无效")
		return
	}
	result, err := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken).Evaluation(c.Request.Context(), c.Param("id"), c.GetString("requestId"))
	if err != nil {
		var upstream *aiclient.Error
		if errors.As(err, &upstream) {
			contract.WriteError(c, upstream.StatusCode, upstream.Code, upstream.Message)
			return
		}
		contract.WriteError(c, http.StatusServiceUnavailable, "INTERNAL", "评测导出失败")
		return
	}
	c.Header("Content-Disposition", `attachment; filename="evaluation-`+c.Param("id")+`.json"`)
	c.JSON(http.StatusOK, result)
}

func (a *EvaluationApi) ExportMarkdown(c *gin.Context) {
	if !requireSystemAdmin(c) {
		return
	}
	if _, err := uuid.Parse(c.Param("id")); err != nil {
		contract.WriteError(c, http.StatusBadRequest, "VALIDATION_FAILED", "评测 ID 无效")
		return
	}
	result, err := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken).EvaluationMarkdown(c.Request.Context(), c.Param("id"), c.GetString("requestId"))
	if err != nil {
		var upstream *aiclient.Error
		if errors.As(err, &upstream) {
			contract.WriteError(c, upstream.StatusCode, upstream.Code, upstream.Message)
			return
		}
		contract.WriteError(c, http.StatusServiceUnavailable, "INTERNAL", "Markdown 评测报告导出失败")
		return
	}
	c.Header("Cache-Control", "private, no-store")
	c.Header("X-Content-Type-Options", "nosniff")
	c.Header("Content-Security-Policy", "default-src 'none'")
	c.Header("Content-Disposition", `attachment; filename="evaluation-report.md"`)
	c.Data(http.StatusOK, "text/markdown; charset=utf-8", result)
}

func (a *ObservabilityApi) Messages(c *gin.Context) {
	if !requireSystemAdmin(c) {
		return
	}
	result, err := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken).MessageMetrics(c.Request.Context(), c.GetString("requestId"), c.Request.URL.Query())
	writeAIResult(c, result, err)
}

func (a *ObservabilityApi) Usage(c *gin.Context) {
	if !requireSystemAdmin(c) {
		return
	}
	result, err := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken).UsageReport(c.Request.Context(), c.GetString("requestId"))
	writeAIResult(c, result, err)
}

func (a *FeedbackApi) List(c *gin.Context) {
	if !requireSystemAdmin(c) {
		return
	}
	result, err := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken).FeedbackList(c.Request.Context(), c.GetString("requestId"), c.Request.URL.Query())
	writeAIResult(c, result, err)
}

func (a *FeedbackApi) Detail(c *gin.Context) {
	if !requireSystemAdmin(c) {
		return
	}
	if _, err := uuid.Parse(c.Param("id")); err != nil {
		contract.WriteError(c, http.StatusBadRequest, "VALIDATION_FAILED", "消息 ID 无效")
		return
	}
	result, err := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken).FeedbackDetail(c.Request.Context(), c.Param("id"), c.GetString("requestId"))
	writeAIResult(c, result, err)
}

func (a *FeedbackApi) Golden(c *gin.Context) {
	if !requireSystemAdmin(c) {
		return
	}
	if _, err := uuid.Parse(c.Param("id")); err != nil {
		contract.WriteError(c, http.StatusBadRequest, "VALIDATION_FAILED", "消息 ID 无效")
		return
	}
	var input map[string]any
	if err := c.ShouldBindJSON(&input); err != nil {
		contract.WriteError(c, http.StatusBadRequest, "VALIDATION_FAILED", "金标准参数无效")
		return
	}
	input["user_id"] = knowledgeUserID(c)
	result, err := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken).AddFeedbackGolden(c.Request.Context(), c.Param("id"), c.GetString("requestId"), input)
	if err == nil {
		c.Set("auditObjectId", c.Param("id"))
	}
	writeAIResult(c, result, err)
}

func (a *FeedbackApi) Update(c *gin.Context) {
	if _, err := uuid.Parse(c.Param("id")); err != nil {
		contract.WriteError(c, http.StatusBadRequest, "VALIDATION_FAILED", "消息 ID 无效")
		return
	}
	var input struct {
		Value string `json:"value"`
	}
	if err := c.ShouldBindJSON(&input); err != nil || (input.Value != "helpful" && input.Value != "not_helpful") {
		contract.WriteError(c, http.StatusBadRequest, "VALIDATION_FAILED", "反馈值无效")
		return
	}
	result, err := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken).PutFeedback(c.Request.Context(), c.Param("id"), c.GetString("requestId"), knowledgeUserID(c), input.Value)
	writeAIResult(c, result, err)
}

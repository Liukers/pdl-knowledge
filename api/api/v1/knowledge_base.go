package v1

import (
	"errors"
	"go-vue-admin/internal/contract"
	"go-vue-admin/models"
	v1 "go-vue-admin/services/v1"
	"net/http"
	"strconv"

	"github.com/gin-gonic/gin"
	"github.com/google/uuid"
)

type KnowledgeBaseApi struct {
	service   v1.KnowledgeService
	documents v1.DocumentService
}

func knowledgeUserID(c *gin.Context) uint {
	value, _ := c.Get("userId")
	userID, _ := value.(uint)
	return userID
}

func knowledgeError(c *gin.Context, err error) {
	switch {
	case errors.Is(err, v1.ErrKnowledgeNotFound):
		contract.WriteError(c, http.StatusNotFound, "NOT_FOUND", "知识库不存在")
	case errors.Is(err, v1.ErrKnowledgeForbidden):
		contract.WriteError(c, http.StatusForbidden, "FORBIDDEN", "无该知识库权限")
	case errors.Is(err, v1.ErrKnowledgeValidation):
		contract.WriteError(c, http.StatusBadRequest, "VALIDATION_FAILED", "知识库或成员参数错误")
	default:
		contract.WriteError(c, http.StatusInternalServerError, "INTERNAL", "知识库服务暂不可用")
	}
}

func knowledgeID(c *gin.Context) (string, bool) {
	id := c.Param("id")
	if _, err := uuid.Parse(id); err != nil {
		contract.WriteError(c, http.StatusBadRequest, "VALIDATION_FAILED", "知识库 ID 格式错误")
		return "", false
	}
	return id, true
}

func (a *KnowledgeBaseApi) List(c *gin.Context) {
	page, _ := strconv.Atoi(c.DefaultQuery("page", "1"))
	pageSize, _ := strconv.Atoi(c.DefaultQuery("page_size", "20"))
	result, err := a.service.List(knowledgeUserID(c), page, pageSize, c.Query("search"))
	if err != nil {
		knowledgeError(c, err)
		return
	}
	c.JSON(http.StatusOK, result)
}

func (a *KnowledgeBaseApi) Create(c *gin.Context) {
	var req models.KnowledgeBaseCreateReq
	if err := c.ShouldBindJSON(&req); err != nil {
		contract.WriteError(c, 400, "VALIDATION_FAILED", "请求 JSON 无效")
		return
	}
	result, err := a.service.Create(knowledgeUserID(c), &req)
	if err != nil {
		knowledgeError(c, err)
		return
	}
	c.Set("auditObjectId", result.ID)
	c.JSON(http.StatusCreated, result)
}

func (a *KnowledgeBaseApi) Get(c *gin.Context) {
	id, ok := knowledgeID(c)
	if !ok {
		return
	}
	result, err := a.service.Get(id, knowledgeUserID(c))
	if err != nil {
		knowledgeError(c, err)
		return
	}
	c.JSON(http.StatusOK, result)
}

func (a *KnowledgeBaseApi) RetrievalTest(c *gin.Context) {
	id, ok := knowledgeID(c)
	if !ok {
		return
	}
	var req models.RetrievalTestReq
	if err := c.ShouldBindJSON(&req); err != nil {
		contract.WriteError(c, http.StatusBadRequest, "VALIDATION_FAILED", "请求 JSON 无效")
		return
	}
	result, err := a.service.RetrievalTest(c.Request.Context(), id, knowledgeUserID(c), req.Question, c.GetString("requestId"))
	if err != nil {
		lifecycleError(c, err)
		return
	}
	c.JSON(http.StatusOK, result)
}

func (a *KnowledgeBaseApi) Update(c *gin.Context) {
	id, ok := knowledgeID(c)
	if !ok {
		return
	}
	var req models.KnowledgeBaseUpdateReq
	if err := c.ShouldBindJSON(&req); err != nil {
		contract.WriteError(c, 400, "VALIDATION_FAILED", "请求 JSON 无效")
		return
	}
	result, err := a.service.Update(id, knowledgeUserID(c), &req)
	if err != nil {
		knowledgeError(c, err)
		return
	}
	c.JSON(http.StatusOK, result)
}

func (a *KnowledgeBaseApi) Delete(c *gin.Context) {
	id, ok := knowledgeID(c)
	if !ok {
		return
	}
	if err := a.documents.DeleteKnowledgeBase(c.Request.Context(), id, knowledgeUserID(c), c.GetString("requestId")); err != nil {
		lifecycleError(c, err)
		return
	}
	c.JSON(http.StatusOK, gin.H{"deleted": true})
}

func (a *KnowledgeBaseApi) Members(c *gin.Context) {
	id, ok := knowledgeID(c)
	if !ok {
		return
	}
	result, err := a.service.Members(id, knowledgeUserID(c))
	if err != nil {
		knowledgeError(c, err)
		return
	}
	c.JSON(http.StatusOK, gin.H{"items": result})
}

func (a *KnowledgeBaseApi) SaveMembers(c *gin.Context) {
	id, ok := knowledgeID(c)
	if !ok {
		return
	}
	var req models.KBMembersSaveReq
	if err := c.ShouldBindJSON(&req); err != nil {
		contract.WriteError(c, 400, "VALIDATION_FAILED", "请求 JSON 无效")
		return
	}
	result, err := a.service.SaveMembers(id, knowledgeUserID(c), &req)
	if err != nil {
		knowledgeError(c, err)
		return
	}
	c.JSON(http.StatusOK, gin.H{"items": result})
}

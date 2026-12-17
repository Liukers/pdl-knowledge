package v1

import (
	"errors"
	"go-vue-admin/internal/contract"
	v1 "go-vue-admin/services/v1"
	"net/http"

	"github.com/gin-gonic/gin"
)

type AuditApi struct{}

func (a *AuditApi) List(c *gin.Context) {
	var filter v1.AuditListFilter
	if err := c.ShouldBindQuery(&filter); err != nil {
		contract.WriteError(c, http.StatusBadRequest, "VALIDATION_FAILED", "审计筛选参数无效")
		return
	}
	result, err := (&v1.AuditService{}).List(knowledgeUserID(c), filter)
	if err != nil {
		if errors.Is(err, v1.ErrKnowledgeForbidden) {
			contract.WriteError(c, http.StatusForbidden, "FORBIDDEN", "仅系统管理员可查询审计")
			return
		}
		if errors.Is(err, v1.ErrKnowledgeValidation) {
			contract.WriteError(c, http.StatusBadRequest, "VALIDATION_FAILED", "时间格式无效")
			return
		}
		contract.WriteError(c, http.StatusInternalServerError, "INTERNAL", "审计查询失败")
		return
	}
	c.JSON(http.StatusOK, result)
}

package middleware

import (
	"go-vue-admin/global"
	v1 "go-vue-admin/services/v1"

	"github.com/gin-gonic/gin"
)

func PDLAudit(action, objectType string) gin.HandlerFunc {
	return pdlAudit(action, objectType, false)
}

func PDLDebugAudit(action, objectType string) gin.HandlerFunc {
	return pdlAudit(action, objectType, true)
}

func pdlAudit(action, objectType string, debug bool) gin.HandlerFunc {
	return func(c *gin.Context) {
		c.Next()
		result := "failed"
		status := c.Writer.Status()
		if status >= 200 && status < 300 {
			result = "success"
		}
		if status == 403 {
			result = "forbidden"
		}
		userValue, _ := c.Get("userId")
		userID, _ := userValue.(uint)
		objectID := c.Param("id")
		if objectID == "" {
			objectID = c.GetString("auditObjectId")
		}
		service := &v1.AuditService{}
		var err error
		if debug {
			err = service.RecordDebug(userID, action, objectType, objectID, result, c.GetString("requestId"))
		} else {
			err = service.Record(userID, action, objectType, objectID, result, c.GetString("requestId"))
		}
		if err != nil && global.Log != nil {
			global.Log.Errorf("审计写入失败 request_id=%s action=%s", c.GetString("requestId"), action)
		}
	}
}

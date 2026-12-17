package middleware

import (
	"go-vue-admin/global"

	"github.com/gin-gonic/gin"
	"github.com/google/uuid"
)

func PDLRequestID() gin.HandlerFunc {
	return func(c *gin.Context) {
		requestID := c.GetHeader("X-Request-ID")
		if _, err := uuid.Parse(requestID); err != nil {
			requestID = uuid.NewString()
		}
		c.Set("requestId", requestID)
		c.Header("X-Request-ID", requestID)
		if global.Log != nil {
			global.Log.Infof("PDL请求 request_id=%s method=%s path=%s", requestID, c.Request.Method, c.Request.URL.Path)
		}
		c.Next()
		if global.Log != nil {
			global.Log.Infof("PDL响应 request_id=%s method=%s path=%s status=%d", requestID, c.Request.Method, c.Request.URL.Path, c.Writer.Status())
		}
	}
}

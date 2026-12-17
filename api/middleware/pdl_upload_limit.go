package middleware

import (
	"go-vue-admin/internal/contract"
	"net/http"

	"github.com/gin-gonic/gin"
)

func PDLUploadLimit(limit int) gin.HandlerFunc {
	if limit < 1 {
		limit = 1
	}
	slots := make(chan struct{}, limit)
	return func(c *gin.Context) {
		select {
		case slots <- struct{}{}:
			defer func() { <-slots }()
			c.Next()
		default:
			contract.WriteError(c, http.StatusTooManyRequests, "UPLOAD_BUSY", "上传并发已满，请稍后重试")
			c.Abort()
		}
	}
}

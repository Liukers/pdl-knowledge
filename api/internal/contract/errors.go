package contract

import (
	"net/http"

	"github.com/gin-gonic/gin"
)

type ErrorResponse struct {
	Code      string `json:"code"`
	Message   string `json:"message"`
	RequestID string `json:"request_id"`
}

func WriteError(c *gin.Context, status int, code, message string) {
	requestID := c.GetString("requestId")
	c.Header("X-Request-ID", requestID)
	c.JSON(status, ErrorResponse{Code: code, Message: message, RequestID: requestID})
}

func Unauthorized(c *gin.Context) {
	WriteError(c, http.StatusUnauthorized, "UNAUTHORIZED", "未登录或令牌无效")
}

func Internal(c *gin.Context, message string) {
	WriteError(c, http.StatusInternalServerError, "INTERNAL", message)
}

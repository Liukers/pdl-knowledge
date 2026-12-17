package middleware

import (
	"net/http"
	"net/http/httptest"
	"testing"
	"time"

	"github.com/gin-gonic/gin"
)

func TestPDLUploadLimitRejectsWhenFull(t *testing.T) {
	gin.SetMode(gin.TestMode)
	router := gin.New()
	started := make(chan struct{})
	release := make(chan struct{})
	router.POST("/upload", PDLUploadLimit(1), func(c *gin.Context) {
		close(started)
		<-release
		c.Status(http.StatusOK)
	})
	first := httptest.NewRecorder()
	request := httptest.NewRequest(http.MethodPost, "/upload", nil)
	done := make(chan struct{})
	go func() {
		router.ServeHTTP(first, request)
		close(done)
	}()
	select {
	case <-started:
	case <-time.After(time.Second):
		t.Fatal("首个请求未进入处理")
	}
	second := httptest.NewRecorder()
	router.ServeHTTP(second, httptest.NewRequest(http.MethodPost, "/upload", nil))
	if second.Code != http.StatusTooManyRequests {
		t.Fatalf("满载状态码错误: %d", second.Code)
	}
	close(release)
	select {
	case <-done:
	case <-time.After(time.Second):
		t.Fatal("首个请求未完成")
	}
	if first.Code != http.StatusOK {
		t.Fatalf("首个请求未完成: %d", first.Code)
	}
}

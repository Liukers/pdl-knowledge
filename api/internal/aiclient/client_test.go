package aiclient

import (
	"context"
	"errors"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestProviderStatusSendsServiceContext(t *testing.T) {
	const requestID = "11111111-1111-1111-1111-111111111111"
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/internal/providers/status" || r.Header.Get("X-Service-Token") != "service-token" {
			t.Errorf("Provider 状态请求错误: %s", r.URL.Path)
		}
		w.Header().Set("X-Request-ID", requestID)
		_, _ = w.Write([]byte(`{"providers":{"chat":{"status":"configured_unverified","model":"custom"}}}`))
	}))
	defer server.Close()
	result, err := New(server.URL, "service-token").ProviderStatus(context.Background(), requestID)
	if err != nil {
		t.Fatalf("Provider 状态读取失败: %v", err)
	}
	providers := result["providers"].(map[string]any)
	chat := providers["chat"].(map[string]any)
	if chat["status"] != "configured_unverified" || chat["model"] != "custom" {
		t.Fatalf("Provider 状态响应异常: %+v", result)
	}
}

func TestEvaluationMarkdownUsesDedicatedRoute(t *testing.T) {
	const requestID = "11111111-1111-1111-1111-111111111111"
	const runID = "22222222-2222-2222-2222-222222222222"
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/internal/evaluations/"+runID+"/export/markdown" || r.Header.Get("X-Service-Token") != "service-token" {
			t.Errorf("Markdown 导出请求错误: %s", r.URL.Path)
		}
		w.Header().Set("X-Request-ID", requestID)
		_, _ = w.Write([]byte("# 评测报告\n"))
	}))
	defer server.Close()
	content, err := New(server.URL, "service-token").EvaluationMarkdown(context.Background(), runID, requestID)
	if err != nil || string(content) != "# 评测报告\n" {
		t.Fatalf("Markdown 导出异常: content=%q err=%v", content, err)
	}
}

func TestHealthSendsServiceContext(t *testing.T) {
	const requestID = "11111111-1111-1111-1111-111111111111"
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/internal/health/ready" {
			t.Errorf("路径错误: %s", r.URL.Path)
		}
		if r.Header.Get("X-Service-Token") != "secret-service-token" {
			t.Error("缺少服务令牌")
		}
		if r.Header.Get("X-Request-ID") != requestID {
			t.Error("request_id 未透传")
		}
		w.Header().Set("X-Request-ID", requestID)
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"status":"ok","checks":{"postgres":"ok"},"request_id":"` + requestID + `"}`))
	}))
	defer server.Close()

	health, err := New(server.URL, "secret-service-token").Health(context.Background(), requestID)
	if err != nil {
		t.Fatalf("Health 失败: %v", err)
	}
	if health.Status != "ok" || health.Checks["postgres"] != "ok" {
		t.Fatalf("健康响应异常: %+v", health)
	}
}

func TestHealthParsesUpstreamError(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.WriteHeader(http.StatusUnauthorized)
		_, _ = w.Write([]byte(`{"code":"UNAUTHORIZED","message":"denied"}`))
	}))
	defer server.Close()

	_, err := New(server.URL, "wrong").Health(context.Background(), "request-id")
	var upstream *Error
	if !errors.As(err, &upstream) || upstream.StatusCode != http.StatusUnauthorized || upstream.Code != "UNAUTHORIZED" {
		t.Fatalf("上游错误解析异常: %v", err)
	}
}

func TestHealthRejectsMismatchedRequestID(t *testing.T) {
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Request-ID", "different")
		_, _ = w.Write([]byte(`{"status":"ok"}`))
	}))
	defer server.Close()

	if _, err := New(server.URL, "token").Health(context.Background(), "expected"); err == nil {
		t.Fatal("request_id 不一致时应失败")
	}
}

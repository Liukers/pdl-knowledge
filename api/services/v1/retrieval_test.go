package v1

import (
	"context"
	"errors"
	"go-vue-admin/conf"
	"go-vue-admin/global"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestRetrievalTestRequiresEditorAndUsesAuthorizedKB(t *testing.T) {
	f := setupKnowledgeFixture(t)
	previous := global.PDLConfig
	t.Cleanup(func() { global.PDLConfig = previous })
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/internal/retrieval-test" || r.Header.Get("X-Service-Token") != "service-token" {
			t.Errorf("检索内网请求错误: %s", r.URL.Path)
		}
		w.Header().Set("X-Request-ID", r.Header.Get("X-Request-ID"))
		w.Header().Set("Content-Type", "application/json")
		_, _ = w.Write([]byte(`{"debug":true,"candidates":[]}`))
	}))
	defer server.Close()
	global.PDLConfig = &conf.PDLConfig{AIInternalURL: server.URL, ServiceToken: "service-token"}

	for _, role := range []string{"admin", "kb_admin", "editor"} {
		result, err := f.service.RetrievalTest(context.Background(), f.kbID, f.users[role], "年假多少天", "request-id")
		if err != nil || result["debug"] != true {
			t.Errorf("%s 应可执行检索测试: result=%v err=%v", role, result, err)
		}
	}
	for _, role := range []string{"reader", "guest"} {
		_, err := f.service.RetrievalTest(context.Background(), f.kbID, f.users[role], "年假多少天", "request-id")
		if !errors.Is(err, ErrKnowledgeForbidden) {
			t.Errorf("%s 不应执行检索测试: %v", role, err)
		}
	}
	if _, err := f.service.RetrievalTest(context.Background(), f.kbID, f.users["editor"], " ", "request-id"); !errors.Is(err, ErrKnowledgeValidation) {
		t.Errorf("空问题应返回参数错误: %v", err)
	}
}

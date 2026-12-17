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

func TestDocumentParsingRequiresMembershipAndPreservesVersion(t *testing.T) {
	f := setupKnowledgeFixture(t)
	previous := global.PDLConfig
	t.Cleanup(func() { global.PDLConfig = previous })
	const documentID = "11111111-1111-1111-1111-111111111111"
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Request-ID", r.Header.Get("X-Request-ID"))
		w.Header().Set("Content-Type", "application/json")
		switch r.URL.Path {
		case "/internal/documents/" + documentID:
			_, _ = w.Write([]byte(`{"id":"` + documentID + `","kb_id":"` + f.kbID + `","filename":"员工手册.md","status":"ready","enabled":true}`))
		case "/internal/documents/" + documentID + "/parsing":
			if r.URL.Query().Get("version") != "2" || r.Header.Get("X-Service-Token") != "service-token" {
				t.Errorf("解析预览请求错误或缺少服务令牌: %s", r.URL.String())
			}
			_, _ = w.Write([]byte(`{"document_id":"` + documentID + `","version":2,"status":"ready","parsed_text":"解析文本","chunks":[]}`))
		default:
			http.NotFound(w, r)
		}
	}))
	defer server.Close()
	global.PDLConfig = &conf.PDLConfig{AIInternalURL: server.URL, ServiceToken: "service-token"}
	documentService := &DocumentService{}

	for _, role := range []string{"admin", "kb_admin", "editor", "reader"} {
		result, err := documentService.Parsing(context.Background(), documentID, f.users[role], "request-id", 2)
		if err != nil || result.Version != 2 || result.ParsedText == nil || *result.ParsedText != "解析文本" {
			t.Errorf("%s 应可读取指定版本解析预览: result=%+v err=%v", role, result, err)
		}
	}
	if _, err := documentService.Parsing(context.Background(), documentID, f.users["guest"], "request-id", 2); !errors.Is(err, ErrKnowledgeForbidden) {
		t.Errorf("非成员不应读取解析预览: %v", err)
	}
}

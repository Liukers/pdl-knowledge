package v1

import (
	"context"
	"encoding/json"
	"go-vue-admin/conf"
	"go-vue-admin/global"
	"go-vue-admin/internal/aiclient"
	"go-vue-admin/models"
	"net/http"
	"net/http/httptest"
	"testing"
)

func TestChatRefusalUsesOnlySingleAuthorizedKB(t *testing.T) {
	f := setupKnowledgeFixture(t)
	messageA := "知识库 A 自定义拒答"
	messageB := "知识库 B 不应传递"
	if _, err := f.service.Update(f.kbID, f.users["admin"], &models.KnowledgeBaseUpdateReq{RefuseMessage: &messageA}); err != nil {
		t.Fatal(err)
	}
	other, err := f.service.Create(f.users["admin"], &models.KnowledgeBaseCreateReq{Name: "第二知识库"})
	if err != nil {
		t.Fatal(err)
	}
	if _, err := f.service.Update(other.ID, f.users["admin"], &models.KnowledgeBaseUpdateReq{RefuseMessage: &messageB}); err != nil {
		t.Fatal(err)
	}

	previous := global.PDLConfig
	t.Cleanup(func() { global.PDLConfig = previous })
	requests := make(chan aiclient.ChatRequest, 3)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Request-ID", r.Header.Get("X-Request-ID"))
		switch r.URL.Path {
		case "/internal/conversations":
			_, _ = w.Write([]byte(`{"id":"33333333-3333-3333-3333-333333333333","user_id":1,"title":"测试"}`))
		case "/internal/chat":
			var request aiclient.ChatRequest
			if err := json.NewDecoder(r.Body).Decode(&request); err != nil {
				t.Error(err)
			}
			requests <- request
			_, _ = w.Write([]byte("event: done\ndata: {\"outcome\":\"no_evidence\"}\n\n"))
		default:
			http.NotFound(w, r)
		}
	}))
	defer server.Close()
	global.PDLConfig = &conf.PDLConfig{AIInternalURL: server.URL, ServiceToken: "service-token"}
	service := &ChatService{}

	_, response, err := service.Stream(context.Background(), f.users["reader"], "", "无依据问题", []string{f.kbID, other.ID}, "request-a")
	if err != nil {
		t.Fatal(err)
	}
	response.Body.Close()
	mixed := <-requests
	if mixed.Refusal == nil || mixed.Refusal.Message != messageA || mixed.Refusal.Message == messageB {
		t.Fatalf("混合授权应只发送实际授权知识库 A 的配置: %+v", mixed.Refusal)
	}
	if len(mixed.AuthorizedKBIDs) != 1 || mixed.AuthorizedKBIDs[0] != f.kbID {
		t.Fatalf("授权交集错误: %+v", mixed.AuthorizedKBIDs)
	}

	_, response, err = service.Stream(context.Background(), f.users["admin"], "", "无依据问题", []string{f.kbID, other.ID}, "request-b")
	if err != nil {
		t.Fatal(err)
	}
	response.Body.Close()
	multiple := <-requests
	if multiple.Refusal != nil {
		t.Fatalf("多知识库不应发送自定义文案: %+v", multiple.Refusal)
	}
}

package v1

import (
	"go-vue-admin/conf"
	"go-vue-admin/global"
	"go-vue-admin/models"
	"testing"
)

func TestDebugAuditIsExcludedFromDefaultList(t *testing.T) {
	f := setupKnowledgeFixture(t)
	if err := global.DB.AutoMigrate(&models.AIAuditLog{}); err != nil {
		t.Fatal(err)
	}
	previous := global.PDLConfig
	global.PDLConfig = &conf.PDLConfig{ServiceToken: "service-token"}
	t.Cleanup(func() { global.PDLConfig = previous })
	service := &AuditService{}
	if err := service.Record(f.users["editor"], "knowledge_base.update", "knowledge_base", f.kbID, "success", "normal-request"); err != nil {
		t.Fatal(err)
	}
	if err := service.RecordDebug(f.users["editor"], "debug.retrieval_test", "knowledge_base", f.kbID, "success", "debug-request"); err != nil {
		t.Fatal(err)
	}

	normal, err := service.List(f.users["admin"], AuditListFilter{})
	if err != nil || normal["total"] != int64(1) {
		t.Fatalf("默认审计应只包含普通记录: %v %v", normal, err)
	}
	debug, err := service.List(f.users["admin"], AuditListFilter{Debug: "true"})
	if err != nil || debug["total"] != int64(1) {
		t.Fatalf("调试筛选应只包含调试记录: %v %v", debug, err)
	}
	item := debug["items"].([]map[string]any)[0]
	if item["debug"] != true || item["request_id"] != "debug-request" {
		t.Fatalf("调试标记未正确返回: %v", item)
	}
	all, err := service.List(f.users["admin"], AuditListFilter{Debug: "include"})
	if err != nil || all["total"] != int64(2) {
		t.Fatalf("显式 include 应返回全部记录: %v %v", all, err)
	}
}

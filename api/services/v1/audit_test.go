package v1

import (
	"go-vue-admin/global"
	"go-vue-admin/models"
	"testing"

	"gorm.io/driver/sqlite"
	"gorm.io/gorm"
)

func TestAuditRecordsResultWithoutSensitiveBodies(t *testing.T) {
	db, err := gorm.Open(sqlite.Open("file:"+t.Name()+"?mode=memory&cache=shared"), &gorm.Config{})
	if err != nil {
		t.Fatal(err)
	}
	global.DB = db
	t.Cleanup(func() { global.DB = nil })
	if err := db.AutoMigrate(&models.AIAuditLog{}); err != nil {
		t.Fatal(err)
	}
	service := &AuditService{}
	for _, result := range []string{"success", "failed", "forbidden"} {
		if err := service.Record(7, "knowledge_base.members.save", "knowledge_base", "kb-id", result, "request-"+result); err != nil {
			t.Fatal(err)
		}
	}
	var logs []models.AIAuditLog
	if err := db.Order("id ASC").Find(&logs).Error; err != nil {
		t.Fatal(err)
	}
	if len(logs) != 3 {
		t.Fatalf("审计数量错误: %d", len(logs))
	}
	for i, result := range []string{"success", "failed", "forbidden"} {
		if logs[i].Result != result || logs[i].RequestID != "request-"+result || logs[i].UserID != 7 {
			t.Errorf("审计内容错误: %+v", logs[i])
		}
	}
	var count int64
	if err := db.Model(&models.AIAuditLog{}).Where("action LIKE ?", "%password%").Count(&count).Error; err != nil {
		t.Fatal(err)
	}
	if count != 0 {
		t.Error("审计不应包含敏感正文")
	}
}

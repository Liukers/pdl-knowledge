package v1

import (
	"errors"
	"go-vue-admin/global"
	"go-vue-admin/models"
	"strings"
	"testing"

	"github.com/google/uuid"
	"gorm.io/driver/sqlite"
	"gorm.io/gorm"
)

type knowledgeFixture struct {
	service *KnowledgeService
	kbID    string
	users   map[string]uint
}

func setupKnowledgeFixture(t *testing.T) *knowledgeFixture {
	t.Helper()
	db, err := gorm.Open(sqlite.Open("file:"+t.Name()+"?mode=memory&cache=shared"), &gorm.Config{})
	if err != nil {
		t.Fatalf("打开数据库失败: %v", err)
	}
	global.DB = db
	t.Cleanup(func() { global.DB = nil })
	if err := db.AutoMigrate(&models.SystemRole{}, &models.SystemUser{}, &models.KnowledgeBase{}, &models.KBMember{}); err != nil {
		t.Fatalf("迁移失败: %v", err)
	}
	adminRole := models.SystemRole{RoleName: "管理员", RoleCode: "admin", Status: 1}
	userRole := models.SystemRole{RoleName: "用户", RoleCode: "user", Status: 1}
	if err := db.Create(&adminRole).Error; err != nil {
		t.Fatal(err)
	}
	if err := db.Create(&userRole).Error; err != nil {
		t.Fatal(err)
	}
	users := map[string]uint{}
	for _, name := range []string{"admin", "kb_admin", "editor", "reader", "guest"} {
		roleID := userRole.ID
		if name == "admin" {
			roleID = adminRole.ID
		}
		user := models.SystemUser{Username: name, Password: "hash", Status: 1, RoleID: roleID}
		if err := db.Create(&user).Error; err != nil {
			t.Fatal(err)
		}
		users[name] = user.ID
	}
	service := &KnowledgeService{}
	created, err := service.Create(users["admin"], &models.KnowledgeBaseCreateReq{Name: "权限测试库"})
	if err != nil {
		t.Fatalf("创建知识库失败: %v", err)
	}
	_, err = service.SaveMembers(created.ID, users["admin"], &models.KBMembersSaveReq{Members: []models.KBMemberInput{
		{UserID: users["kb_admin"], Role: "kb_admin"},
		{UserID: users["editor"], Role: "editor"},
		{UserID: users["reader"], Role: "reader"},
	}})
	if err != nil {
		t.Fatalf("保存成员失败: %v", err)
	}
	return &knowledgeFixture{service: service, kbID: created.ID, users: users}
}

func TestKnowledgeRoleMatrix(t *testing.T) {
	f := setupKnowledgeFixture(t)
	for _, role := range []string{"admin", "kb_admin", "editor", "reader"} {
		if _, err := f.service.Get(f.kbID, f.users[role]); err != nil {
			t.Errorf("%s 应可读取: %v", role, err)
		}
	}
	if _, err := f.service.Get(f.kbID, f.users["guest"]); !errors.Is(err, ErrKnowledgeForbidden) {
		t.Errorf("访客应被拒绝: %v", err)
	}
	for _, role := range []string{"editor", "reader", "guest"} {
		name := role
		if _, err := f.service.Update(f.kbID, f.users[role], &models.KnowledgeBaseUpdateReq{Name: &name}); !errors.Is(err, ErrKnowledgeForbidden) {
			t.Errorf("%s 不应修改: %v", role, err)
		}
	}
	name := "知识库管理员已修改"
	if _, err := f.service.Update(f.kbID, f.users["kb_admin"], &models.KnowledgeBaseUpdateReq{Name: &name}); err != nil {
		t.Errorf("kb_admin 应可修改: %v", err)
	}
	for _, role := range []string{"editor", "reader", "guest"} {
		if _, err := f.service.Members(f.kbID, f.users[role]); !errors.Is(err, ErrKnowledgeForbidden) {
			t.Errorf("%s 不应管理成员: %v", role, err)
		}
	}
	if _, err := f.service.Create(f.users["kb_admin"], &models.KnowledgeBaseCreateReq{Name: "越权创建"}); !errors.Is(err, ErrKnowledgeForbidden) {
		t.Errorf("非系统管理员不应创建: %v", err)
	}
}

func TestKnowledgeListOnlyReturnsAuthorizedItems(t *testing.T) {
	f := setupKnowledgeFixture(t)
	for _, role := range []string{"admin", "kb_admin", "editor", "reader"} {
		list, err := f.service.List(f.users[role], 1, 20, "")
		if err != nil || list.Total != 1 {
			t.Errorf("%s 列表应只有授权库: total=%d err=%v", role, list.Total, err)
		}
	}
	list, err := f.service.List(f.users["guest"], 1, 20, "")
	if err != nil || list.Total != 0 || len(list.Items) != 0 {
		t.Errorf("访客列表应为空: %+v err=%v", list, err)
	}
}

func TestKnowledgeMemberValidation(t *testing.T) {
	f := setupKnowledgeFixture(t)
	_, err := f.service.SaveMembers(f.kbID, f.users["kb_admin"], &models.KBMembersSaveReq{Members: []models.KBMemberInput{
		{UserID: f.users["reader"], Role: "reader"}, {UserID: f.users["reader"], Role: "editor"},
	}})
	if !errors.Is(err, ErrKnowledgeValidation) {
		t.Errorf("重复成员应返回参数错误: %v", err)
	}
	_, err = f.service.SaveMembers(f.kbID, f.users["kb_admin"], &models.KBMembersSaveReq{Members: []models.KBMemberInput{{UserID: 999999, Role: "reader"}}})
	if !errors.Is(err, ErrKnowledgeValidation) {
		t.Errorf("不存在用户应返回参数错误: %v", err)
	}
	members, err := f.service.Members(f.kbID, f.users["kb_admin"])
	if err != nil || len(members) != 3 {
		t.Errorf("失败保存不应清空原成员: %+v err=%v", members, err)
	}
	members, err = f.service.SaveMembers(f.kbID, f.users["admin"], &models.KBMembersSaveReq{Members: []models.KBMemberInput{}})
	if err != nil || members == nil || len(members) != 0 {
		t.Errorf("清空成员应返回非 nil 空数组: %+v err=%v", members, err)
	}
	members, err = f.service.Members(f.kbID, f.users["admin"])
	if err != nil || members == nil || len(members) != 0 {
		t.Errorf("空成员列表应返回非 nil 空数组: %+v err=%v", members, err)
	}
}

func TestKnowledgeRefusalConfiguration(t *testing.T) {
	f := setupKnowledgeFixture(t)
	created, err := f.service.Create(f.users["admin"], &models.KnowledgeBaseCreateReq{Name: "拒答配置"})
	if err != nil {
		t.Fatal(err)
	}
	if created.RefuseMessage != "" || created.RefuseGuide != "" {
		t.Fatalf("默认拒答配置应为空: %+v", created)
	}
	if _, err := f.service.SaveMembers(created.ID, f.users["admin"], &models.KBMembersSaveReq{Members: []models.KBMemberInput{
		{UserID: f.users["editor"], Role: "editor"},
		{UserID: f.users["reader"], Role: "reader"},
	}}); err != nil {
		t.Fatal(err)
	}
	message := "  当前知识库没有相关制度。  "
	guide := "请联系管理员补充资料。"
	updated, err := f.service.Update(created.ID, f.users["editor"], &models.KnowledgeBaseUpdateReq{RefuseMessage: &message, RefuseGuide: &guide})
	if err != nil || updated.RefuseMessage != "当前知识库没有相关制度。" || updated.RefuseGuide != guide {
		t.Fatalf("编辑者应可维护拒答配置: %+v err=%v", updated, err)
	}
	name := "编辑者越权修改"
	if _, err := f.service.Update(created.ID, f.users["editor"], &models.KnowledgeBaseUpdateReq{Name: &name}); !errors.Is(err, ErrKnowledgeForbidden) {
		t.Fatalf("编辑者不应修改名称: %v", err)
	}
	if _, err := f.service.Update(created.ID, f.users["reader"], &models.KnowledgeBaseUpdateReq{RefuseMessage: &message}); !errors.Is(err, ErrKnowledgeForbidden) {
		t.Fatalf("读者不应修改拒答配置: %v", err)
	}
	tooLong := string([]rune(strings.Repeat("长", 501)))
	if _, err := f.service.Update(created.ID, f.users["admin"], &models.KnowledgeBaseUpdateReq{RefuseMessage: &tooLong}); !errors.Is(err, ErrKnowledgeValidation) {
		t.Fatalf("拒答文案超过 500 字应被拒绝: %v", err)
	}
	empty := "  "
	cleared, err := f.service.Update(created.ID, f.users["admin"], &models.KnowledgeBaseUpdateReq{RefuseMessage: &empty, RefuseGuide: &empty})
	if err != nil || cleared.RefuseMessage != "" || cleared.RefuseGuide != "" {
		t.Fatalf("空文案应恢复默认: %+v err=%v", cleared, err)
	}
}

func TestKnowledgeDeleteAndNotFound(t *testing.T) {
	f := setupKnowledgeFixture(t)
	if err := f.service.Delete(f.kbID, f.users["reader"]); !errors.Is(err, ErrKnowledgeForbidden) {
		t.Errorf("读者不应删除: %v", err)
	}
	if err := f.service.Delete(f.kbID, f.users["kb_admin"]); err != nil {
		t.Errorf("kb_admin 应可删除: %v", err)
	}
	if _, err := f.service.Get(f.kbID, f.users["admin"]); !errors.Is(err, ErrKnowledgeNotFound) {
		t.Errorf("删除后应不存在: %v", err)
	}
	if _, err := f.service.Get(uuid.NewString(), f.users["admin"]); !errors.Is(err, ErrKnowledgeNotFound) {
		t.Errorf("未知 ID 应不存在: %v", err)
	}
}

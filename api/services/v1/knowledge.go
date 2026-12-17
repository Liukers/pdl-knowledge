package v1

import (
	"context"
	"errors"
	"go-vue-admin/global"
	"go-vue-admin/internal/aiclient"
	"go-vue-admin/models"
	"go-vue-admin/models/constants"
	"strings"
	"time"

	"github.com/google/uuid"
	"gorm.io/gorm"
)

var (
	ErrKnowledgeNotFound   = errors.New("知识库不存在")
	ErrKnowledgeForbidden  = errors.New("无知识库权限")
	ErrKnowledgeValidation = errors.New("知识库参数错误")
)

type KnowledgeService struct{}

func (s *KnowledgeService) IsAdmin(userID uint) (bool, error) {
	return s.isAdmin(userID)
}

func (s *KnowledgeService) isAdmin(userID uint) (bool, error) {
	var count int64
	err := global.DB.Model(&models.SystemUser{}).
		Joins("JOIN system_role ON system_role.id = system_user.role_id").
		Where("system_user.id = ? AND system_role.role_code = ?", userID, constants.RoleCodeAdmin).
		Count(&count).Error
	return count > 0, err
}

func (s *KnowledgeService) authorize(kbID string, userID uint, admin bool, roles ...string) (*models.KnowledgeBase, string, error) {
	var kb models.KnowledgeBase
	if err := global.DB.First(&kb, "id = ?", kbID).Error; err != nil {
		if errors.Is(err, gorm.ErrRecordNotFound) {
			return nil, "", ErrKnowledgeNotFound
		}
		return nil, "", err
	}
	if admin {
		return &kb, "system_admin", nil
	}
	var member models.KBMember
	if err := global.DB.First(&member, "kb_id = ? AND user_id = ?", kbID, userID).Error; err != nil {
		if errors.Is(err, gorm.ErrRecordNotFound) {
			return nil, "", ErrKnowledgeForbidden
		}
		return nil, "", err
	}
	for _, role := range roles {
		if member.Role == role {
			return &kb, member.Role, nil
		}
	}
	return nil, "", ErrKnowledgeForbidden
}

func knowledgeResponse(kb *models.KnowledgeBase, role string) models.KnowledgeBaseRes {
	return models.KnowledgeBaseRes{
		ID: kb.ID, Name: kb.Name, Description: kb.Description, Status: kb.Status,
		RefuseMessage: kb.RefuseMessage, RefuseGuide: kb.RefuseGuide,
		CreatedBy: kb.CreatedBy, Role: role, CreatedAt: kb.CreatedAt, UpdatedAt: kb.UpdatedAt,
	}
}

func (s *KnowledgeService) List(userID uint, page, pageSize int, search string) (*models.KnowledgeBaseListRes, error) {
	if page < 1 {
		page = 1
	}
	if pageSize < 1 || pageSize > 100 {
		pageSize = 20
	}
	admin, err := s.isAdmin(userID)
	if err != nil {
		return nil, err
	}
	query := global.DB.Model(&models.KnowledgeBase{})
	if !admin {
		query = query.Joins("JOIN kb_member ON kb_member.kb_id = knowledge_base.id AND kb_member.user_id = ?", userID)
	}
	if search = strings.TrimSpace(search); search != "" {
		query = query.Where("knowledge_base.name LIKE ?", "%"+search+"%")
	}
	var total int64
	if err := query.Count(&total).Error; err != nil {
		return nil, err
	}
	var items []models.KnowledgeBase
	if err := query.Order("knowledge_base.created_at DESC").Offset((page - 1) * pageSize).Limit(pageSize).Find(&items).Error; err != nil {
		return nil, err
	}
	result := &models.KnowledgeBaseListRes{Items: make([]models.KnowledgeBaseRes, 0, len(items)), Total: total, Page: page, PageSize: pageSize}
	for i := range items {
		role := "system_admin"
		if !admin {
			var member models.KBMember
			if err := global.DB.First(&member, "kb_id = ? AND user_id = ?", items[i].ID, userID).Error; err != nil {
				return nil, err
			}
			role = member.Role
		}
		result.Items = append(result.Items, knowledgeResponse(&items[i], role))
	}
	return result, nil
}

func (s *KnowledgeService) Create(userID uint, req *models.KnowledgeBaseCreateReq) (*models.KnowledgeBaseRes, error) {
	admin, err := s.isAdmin(userID)
	if err != nil {
		return nil, err
	}
	if !admin {
		return nil, ErrKnowledgeForbidden
	}
	name := strings.TrimSpace(req.Name)
	if name == "" || len([]rune(name)) > 128 || len([]rune(req.Description)) > 1024 {
		return nil, ErrKnowledgeValidation
	}
	kb := &models.KnowledgeBase{ID: uuid.NewString(), Name: name, Description: req.Description, Status: "active", CreatedBy: userID}
	err = global.DB.Transaction(func(tx *gorm.DB) error {
		if err := tx.Create(kb).Error; err != nil {
			return err
		}
		return tx.Create(&models.KBMember{KBID: kb.ID, UserID: userID, Role: "kb_admin"}).Error
	})
	if err != nil {
		return nil, err
	}
	response := knowledgeResponse(kb, "system_admin")
	return &response, nil
}

func (s *KnowledgeService) Get(kbID string, userID uint) (*models.KnowledgeBaseRes, error) {
	admin, err := s.isAdmin(userID)
	if err != nil {
		return nil, err
	}
	kb, role, err := s.authorize(kbID, userID, admin, "kb_admin", "editor", "reader")
	if err != nil {
		return nil, err
	}
	response := knowledgeResponse(kb, role)
	return &response, nil
}

func (s *KnowledgeService) RetrievalTest(ctx context.Context, kbID string, userID uint, question, requestID string) (map[string]any, error) {
	question = strings.TrimSpace(question)
	if question == "" || len([]rune(question)) > 2000 {
		return nil, ErrKnowledgeValidation
	}
	admin, err := s.isAdmin(userID)
	if err != nil {
		return nil, err
	}
	if _, _, err := s.authorize(kbID, userID, admin, "kb_admin", "editor"); err != nil {
		return nil, err
	}
	return aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken).RetrievalTest(ctx, kbID, question, requestID)
}

func (s *KnowledgeService) Update(kbID string, userID uint, req *models.KnowledgeBaseUpdateReq) (*models.KnowledgeBaseRes, error) {
	admin, err := s.isAdmin(userID)
	if err != nil {
		return nil, err
	}
	kb, role, err := s.authorize(kbID, userID, admin, "kb_admin", "editor")
	if err != nil {
		return nil, err
	}
	if role != "system_admin" && role != "kb_admin" && (req.Name != nil || req.Description != nil) {
		return nil, ErrKnowledgeForbidden
	}
	updates := map[string]interface{}{"updated_at": time.Now().UTC()}
	if req.Name != nil {
		name := strings.TrimSpace(*req.Name)
		if name == "" || len([]rune(name)) > 128 {
			return nil, ErrKnowledgeValidation
		}
		updates["name"] = name
	}
	if req.Description != nil {
		if len([]rune(*req.Description)) > 1024 {
			return nil, ErrKnowledgeValidation
		}
		updates["description"] = *req.Description
	}
	if req.RefuseMessage != nil {
		if len([]rune(*req.RefuseMessage)) > 500 {
			return nil, ErrKnowledgeValidation
		}
		updates["refuse_message"] = strings.TrimSpace(*req.RefuseMessage)
	}
	if req.RefuseGuide != nil {
		if len([]rune(*req.RefuseGuide)) > 1000 {
			return nil, ErrKnowledgeValidation
		}
		updates["refuse_guide"] = strings.TrimSpace(*req.RefuseGuide)
	}
	if err := global.DB.Model(kb).Updates(updates).Error; err != nil {
		return nil, err
	}
	if err := global.DB.First(kb, "id = ?", kbID).Error; err != nil {
		return nil, err
	}
	response := knowledgeResponse(kb, role)
	return &response, nil
}

func (s *KnowledgeService) Delete(kbID string, userID uint) error {
	admin, err := s.isAdmin(userID)
	if err != nil {
		return err
	}
	if _, _, err := s.authorize(kbID, userID, admin, "kb_admin"); err != nil {
		return err
	}
	return global.DB.Transaction(func(tx *gorm.DB) error {
		if err := tx.Delete(&models.KBMember{}, "kb_id = ?", kbID).Error; err != nil {
			return err
		}
		return tx.Delete(&models.KnowledgeBase{}, "id = ?", kbID).Error
	})
}

func (s *KnowledgeService) Members(kbID string, userID uint) ([]models.KBMemberRes, error) {
	admin, err := s.isAdmin(userID)
	if err != nil {
		return nil, err
	}
	if _, _, err := s.authorize(kbID, userID, admin, "kb_admin"); err != nil {
		return nil, err
	}
	members := make([]models.KBMemberRes, 0)
	err = global.DB.Model(&models.KBMember{}).
		Select("kb_member.user_id, system_user.username, system_user.nickname, kb_member.role, kb_member.created_at").
		Joins("JOIN system_user ON system_user.id = kb_member.user_id").
		Where("kb_member.kb_id = ?", kbID).Order("kb_member.created_at ASC").Scan(&members).Error
	return members, err
}

func (s *KnowledgeService) SaveMembers(kbID string, userID uint, req *models.KBMembersSaveReq) ([]models.KBMemberRes, error) {
	admin, err := s.isAdmin(userID)
	if err != nil {
		return nil, err
	}
	if _, _, err := s.authorize(kbID, userID, admin, "kb_admin"); err != nil {
		return nil, err
	}
	seen := map[uint]bool{}
	for _, member := range req.Members {
		if member.UserID == 0 || seen[member.UserID] || (member.Role != "kb_admin" && member.Role != "editor" && member.Role != "reader") {
			return nil, ErrKnowledgeValidation
		}
		seen[member.UserID] = true
		var count int64
		if err := global.DB.Model(&models.SystemUser{}).Where("id = ?", member.UserID).Count(&count).Error; err != nil {
			return nil, err
		}
		if count == 0 {
			return nil, ErrKnowledgeValidation
		}
	}
	err = global.DB.Transaction(func(tx *gorm.DB) error {
		if err := tx.Delete(&models.KBMember{}, "kb_id = ?", kbID).Error; err != nil {
			return err
		}
		for _, input := range req.Members {
			if err := tx.Create(&models.KBMember{KBID: kbID, UserID: input.UserID, Role: input.Role}).Error; err != nil {
				return err
			}
		}
		return nil
	})
	if err != nil {
		return nil, err
	}
	return s.Members(kbID, userID)
}

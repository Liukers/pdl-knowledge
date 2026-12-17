package v1

import (
	"crypto/hmac"
	"crypto/sha256"
	"encoding/hex"
	"go-vue-admin/global"
	"go-vue-admin/models"
	"strconv"
	"time"
)

type AuditService struct{}

type AuditListFilter struct {
	UserID     uint   `form:"user_id"`
	Action     string `form:"action"`
	ObjectType string `form:"object_type"`
	ObjectID   string `form:"object_id"`
	Result     string `form:"result"`
	RequestID  string `form:"request_id"`
	Debug      string `form:"debug"`
	From       string `form:"from"`
	To         string `form:"to"`
	Page       int    `form:"page"`
	PageSize   int    `form:"page_size"`
}

func (s *AuditService) Record(userID uint, action, objectType, objectID, result, requestID string) error {
	return s.record(userID, action, objectType, objectID, result, requestID, false)
}

func (s *AuditService) RecordDebug(userID uint, action, objectType, objectID, result, requestID string) error {
	return s.record(userID, action, objectType, objectID, result, requestID, true)
}

func (s *AuditService) record(userID uint, action, objectType, objectID, result, requestID string, debug bool) error {
	if objectID == "" {
		objectID = "unknown"
	}
	return global.DB.Create(&models.AIAuditLog{
		UserID: userID, Action: action, ObjectType: objectType, ObjectID: objectID,
		Result: result, Debug: debug, RequestID: requestID, CreatedAt: time.Now().UTC(),
	}).Error
}

func auditUserHash(userID uint) string {
	mac := hmac.New(sha256.New, []byte(global.PDLConfig.ServiceToken))
	_, _ = mac.Write([]byte(strconv.FormatUint(uint64(userID), 10)))
	return hex.EncodeToString(mac.Sum(nil))[:16]
}

func (s *AuditService) List(userID uint, filter AuditListFilter) (map[string]any, error) {
	admin, err := (&KnowledgeService{}).IsAdmin(userID)
	if err != nil {
		return nil, err
	}
	if !admin {
		return nil, ErrKnowledgeForbidden
	}
	query := global.DB.Model(&models.AIAuditLog{})
	switch filter.Debug {
	case "true":
		query = query.Where("debug = ?", true)
	case "include":
	default:
		query = query.Where("debug = ?", false)
	}
	if filter.UserID > 0 {
		query = query.Where("user_id = ?", filter.UserID)
	}
	if filter.Action != "" {
		query = query.Where("action = ?", filter.Action)
	}
	if filter.ObjectType != "" {
		query = query.Where("object_type = ?", filter.ObjectType)
	}
	if filter.ObjectID != "" {
		query = query.Where("object_id = ?", filter.ObjectID)
	}
	if filter.Result != "" {
		query = query.Where("result = ?", filter.Result)
	}
	if filter.RequestID != "" {
		query = query.Where("request_id = ?", filter.RequestID)
	}
	for value, column := range map[string]string{filter.From: "created_at >=", filter.To: "created_at <="} {
		if value == "" {
			continue
		}
		parsed, parseErr := time.Parse(time.RFC3339, value)
		if parseErr != nil {
			return nil, ErrKnowledgeValidation
		}
		query = query.Where(column+" ?", parsed)
	}
	var total int64
	if err := query.Count(&total).Error; err != nil {
		return nil, err
	}
	page := filter.Page
	if page < 1 {
		page = 1
	}
	pageSize := filter.PageSize
	if pageSize < 1 || pageSize > 100 {
		pageSize = 50
	}
	var logs []models.AIAuditLog
	if err := query.Order("created_at DESC").Offset((page - 1) * pageSize).Limit(pageSize).Find(&logs).Error; err != nil {
		return nil, err
	}
	items := make([]map[string]any, 0, len(logs))
	for _, item := range logs {
		items = append(items, map[string]any{
			"id": item.ID, "user_id": item.UserID, "user_hash": auditUserHash(item.UserID),
			"action": item.Action, "object_type": item.ObjectType, "object_id": item.ObjectID,
			"result": item.Result, "debug": item.Debug, "request_id": item.RequestID, "created_at": item.CreatedAt,
		})
	}
	return map[string]any{"items": items, "total": total, "page": page, "page_size": pageSize}, nil
}

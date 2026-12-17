package models

import "time"

type KnowledgeBase struct {
	ID            string    `gorm:"column:id;type:char(36);primaryKey" json:"id"`
	Name          string    `gorm:"column:name;type:varchar(128);not null;check:chk_knowledge_base_name_not_empty,TRIM(name) <> ''" json:"name"`
	Description   string    `gorm:"column:description;type:varchar(1024)" json:"description"`
	RefuseMessage string    `gorm:"column:refuse_message;type:varchar(500);not null;default:''" json:"refuseMessage"`
	RefuseGuide   string    `gorm:"column:refuse_guide;type:varchar(1000);not null;default:''" json:"refuseGuide"`
	Status        string    `gorm:"column:status;type:varchar(32);not null;default:active;index" json:"status"`
	CreatedBy     uint      `gorm:"column:created_by;not null;index" json:"createdBy"`
	CreatedAt     time.Time `gorm:"column:created_at;not null" json:"createdAt"`
	UpdatedAt     time.Time `gorm:"column:updated_at;not null" json:"updatedAt"`
}

func (KnowledgeBase) TableName() string { return "knowledge_base" }

type KBMember struct {
	KBID      string    `gorm:"column:kb_id;type:char(36);primaryKey" json:"kbId"`
	UserID    uint      `gorm:"column:user_id;primaryKey" json:"userId"`
	Role      string    `gorm:"column:role;type:varchar(32);not null" json:"role"`
	CreatedAt time.Time `gorm:"column:created_at;not null" json:"createdAt"`
}

func (KBMember) TableName() string { return "kb_member" }

type AIProviderConfig struct {
	ID           string    `gorm:"column:id;type:char(36);primaryKey" json:"id"`
	Name         string    `gorm:"column:name;type:varchar(128);not null;uniqueIndex" json:"name"`
	ProviderType string    `gorm:"column:provider_type;type:varchar(32);not null;index" json:"providerType"`
	Driver       string    `gorm:"column:driver;type:varchar(64);not null" json:"driver"`
	BaseURLEnv   string    `gorm:"column:base_url_env;type:varchar(128);not null" json:"baseUrlEnv"`
	APIKeyEnv    string    `gorm:"column:api_key_env;type:varchar(128);not null" json:"apiKeyEnv"`
	ModelEnv     string    `gorm:"column:model_env;type:varchar(128);not null" json:"modelEnv"`
	Enabled      bool      `gorm:"column:enabled;not null;default:false" json:"enabled"`
	CreatedAt    time.Time `gorm:"column:created_at;not null" json:"createdAt"`
	UpdatedAt    time.Time `gorm:"column:updated_at;not null" json:"updatedAt"`
}

func (AIProviderConfig) TableName() string { return "ai_provider_config" }

type AIAuditLog struct {
	ID         uint      `gorm:"column:id;primaryKey;autoIncrement" json:"id"`
	UserID     uint      `gorm:"column:user_id;not null;index" json:"userId"`
	Action     string    `gorm:"column:action;type:varchar(64);not null" json:"action"`
	ObjectType string    `gorm:"column:object_type;type:varchar(64);not null" json:"objectType"`
	ObjectID   string    `gorm:"column:object_id;type:varchar(64);not null" json:"objectId"`
	Result     string    `gorm:"column:result;type:varchar(32);not null" json:"result"`
	Debug      bool      `gorm:"column:debug;not null;default:false;index" json:"debug"`
	RequestID  string    `gorm:"column:request_id;type:char(36);not null;index" json:"requestId"`
	CreatedAt  time.Time `gorm:"column:created_at;not null;index" json:"createdAt"`
}

func (AIAuditLog) TableName() string { return "ai_audit_log" }

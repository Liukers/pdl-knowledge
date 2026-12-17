package models

import "time"

type CompensationTask struct {
	ID          string     `gorm:"column:id;type:char(36);primaryKey" json:"id"`
	Type        string     `gorm:"column:type;type:varchar(64);not null;index:idx_compensation_type_object,priority:1" json:"type"`
	ObjectID    string     `gorm:"column:object_id;type:varchar(512);not null;index:idx_compensation_type_object,priority:2" json:"objectId"`
	Payload     string     `gorm:"column:payload;type:json;not null" json:"payload"`
	Status      string     `gorm:"column:status;type:varchar(32);not null;default:pending;index" json:"status"`
	Attempts    int        `gorm:"column:attempts;not null;default:0" json:"attempts"`
	MaxAttempts int        `gorm:"column:max_attempts;not null;default:3" json:"maxAttempts"`
	NextRetryAt *time.Time `gorm:"column:next_retry_at;index" json:"nextRetryAt"`
	LastError   string     `gorm:"column:last_error;type:text" json:"lastError"`
	RequestID   string     `gorm:"column:request_id;type:char(36);not null;index" json:"requestId"`
	CreatedAt   time.Time  `gorm:"column:created_at;not null" json:"createdAt"`
	UpdatedAt   time.Time  `gorm:"column:updated_at;not null" json:"updatedAt"`
}

func (CompensationTask) TableName() string { return "compensation_task" }

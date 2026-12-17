package models

import "time"

type KnowledgeBaseCreateReq struct {
	Name        string `json:"name"`
	Description string `json:"description"`
}

type KnowledgeBaseUpdateReq struct {
	Name          *string `json:"name"`
	Description   *string `json:"description"`
	RefuseMessage *string `json:"refuse_message"`
	RefuseGuide   *string `json:"refuse_guide"`
}

type RetrievalTestReq struct {
	Question string `json:"question"`
}

type KnowledgeBaseRes struct {
	ID            string    `json:"id"`
	Name          string    `json:"name"`
	Description   string    `json:"description"`
	RefuseMessage string    `json:"refuse_message"`
	RefuseGuide   string    `json:"refuse_guide"`
	Status        string    `json:"status"`
	CreatedBy     uint      `json:"created_by"`
	Role          string    `json:"role"`
	CreatedAt     time.Time `json:"created_at"`
	UpdatedAt     time.Time `json:"updated_at"`
}

type KnowledgeBaseListRes struct {
	Items    []KnowledgeBaseRes `json:"items"`
	Total    int64              `json:"total"`
	Page     int                `json:"page"`
	PageSize int                `json:"page_size"`
}

type KBMemberInput struct {
	UserID uint   `json:"user_id"`
	Role   string `json:"role"`
}

type KBMembersSaveReq struct {
	Members []KBMemberInput `json:"members"`
}

type KBMemberRes struct {
	UserID    uint      `json:"user_id"`
	Username  string    `json:"username"`
	Nickname  string    `json:"nickname"`
	Role      string    `json:"role"`
	CreatedAt time.Time `json:"created_at"`
}

package v1

import (
	"context"
	"github.com/google/uuid"
	"go-vue-admin/global"
	"go-vue-admin/internal/aiclient"
	"net/http"
	"strings"
)

type ChatService struct{}

func (s *ChatService) Stream(ctx context.Context, userID uint, conversationID, question string, kbIDs []string, requestID string) (*aiclient.ChatRequest, *http.Response, error) {
	if strings.TrimSpace(question) == "" || len(kbIDs) == 0 {
		return nil, nil, ErrKnowledgeValidation
	}
	conversations := &ConversationService{}
	if conversationID == "" {
		created, err := conversations.client().CreateConversation(ctx, userID, "新会话", requestID)
		if err != nil {
			return nil, nil, err
		}
		conversationID = created.ID
	} else {
		conversation, err := conversations.client().Conversation(ctx, conversationID, requestID)
		if err != nil {
			return nil, nil, err
		}
		if conversation.UserID != userID {
			return nil, nil, ErrKnowledgeForbidden
		}
	}
	authorized := make([]string, 0, len(kbIDs))
	refusal := &aiclient.RefusalConfig{}
	seen := map[string]bool{}
	for _, id := range kbIDs {
		if seen[id] {
			continue
		}
		seen[id] = true
		if kb, err := (&KnowledgeService{}).Get(id, userID); err == nil {
			authorized = append(authorized, id)
			refusal.Message = kb.RefuseMessage
			refusal.Guide = kb.RefuseGuide
		}
	}
	if len(authorized) == 0 {
		return nil, nil, ErrKnowledgeForbidden
	}
	client := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken)
	request := &aiclient.ChatRequest{ConversationID: conversationID, UserID: userID, Question: question, AuthorizedKBIDs: authorized, AssistantMessageID: uuid.NewString()}
	if len(authorized) == 1 {
		request.Refusal = refusal
	}
	response, err := client.StreamChat(ctx, requestID, *request)
	return request, response, err
}

package v1

import (
	"context"
	"errors"
	"go-vue-admin/global"
	"go-vue-admin/internal/aiclient"
)

type ConversationService struct{}

func (s *ConversationService) client() *aiclient.Client {
	return aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken)
}
func (s *ConversationService) Create(ctx context.Context, userID uint, title, requestID string) (*aiclient.ConversationInfo, error) {
	return s.client().CreateConversation(ctx, userID, title, requestID)
}
func (s *ConversationService) List(ctx context.Context, userID uint, requestID string) (map[string]any, error) {
	return s.client().Conversations(ctx, userID, requestID)
}
func (s *ConversationService) Messages(ctx context.Context, id string, userID uint, requestID string) (map[string]any, error) {
	conversation, err := s.client().Conversation(ctx, id, requestID)
	if err != nil {
		return nil, err
	}
	if conversation.UserID != userID {
		return nil, ErrKnowledgeForbidden
	}
	return s.client().Messages(ctx, id, userID, requestID)
}

func (s *ConversationService) Export(ctx context.Context, id string, userID uint, requestID string) (*aiclient.ConversationExportData, error) {
	conversation, err := s.client().Conversation(ctx, id, requestID)
	if err != nil {
		return nil, err
	}
	if conversation.UserID != userID {
		return nil, ErrKnowledgeForbidden
	}
	exported, err := s.client().ConversationExport(ctx, id, userID, requestID)
	if err != nil {
		return nil, err
	}
	access := map[string]bool{}
	for messageIndex := range exported.Messages {
		filtered := make([]aiclient.ConversationCitationExport, 0)
		for _, citation := range exported.Messages[messageIndex].Citations {
			if !citation.Accessible || citation.KBID == "" {
				continue
			}
			allowed, checked := access[citation.KBID]
			if !checked {
				_, err := (&KnowledgeService{}).Get(citation.KBID, userID)
				if errors.Is(err, ErrKnowledgeForbidden) || errors.Is(err, ErrKnowledgeNotFound) {
					allowed = false
				} else if err != nil {
					return nil, err
				} else {
					allowed = true
				}
				access[citation.KBID] = allowed
			}
			if allowed {
				filtered = append(filtered, citation)
			}
		}
		exported.Messages[messageIndex].Citations = filtered
	}
	return exported, nil
}

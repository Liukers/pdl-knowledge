package v1

import (
	"bytes"
	"context"
	"crypto/sha256"
	"encoding/hex"
	"encoding/json"
	"errors"
	"go-vue-admin/global"
	"go-vue-admin/internal/aiclient"
	"go-vue-admin/models"
	"net/url"
	"path/filepath"
	"strings"
	"time"

	"github.com/google/uuid"
	"github.com/minio/minio-go/v7"
	"github.com/minio/minio-go/v7/pkg/credentials"
)

var ErrUploadRejected = errors.New("上传文件不合格")

type DocumentUploadInput struct {
	KBID           string
	DocumentID     string
	UserID         uint
	Filename       string
	MimeType       string
	Content        []byte
	IdempotencyKey string
	RequestID      string
}

type DocumentService struct{}

func (s *DocumentService) Upload(ctx context.Context, input DocumentUploadInput) (*aiclient.DocumentRegistrationResponse, error) {
	admin, err := (&KnowledgeService{}).isAdmin(input.UserID)
	if err != nil {
		return nil, err
	}
	if _, _, err := (&KnowledgeService{}).authorize(input.KBID, input.UserID, admin, "kb_admin", "editor"); err != nil {
		return nil, err
	}
	key := strings.TrimSpace(input.IdempotencyKey)
	if key == "" {
		key = uuid.NewString()
	}
	if len(key) < 8 || len(key) > 128 {
		return nil, ErrUploadRejected
	}
	documentID := uuid.NewSHA1(uuid.NameSpaceURL, []byte(input.KBID+":"+key)).String()
	ext := strings.ToLower(filepath.Ext(input.Filename))
	hash := sha256.Sum256(input.Content)
	hashString := hex.EncodeToString(hash[:])
	objectKey := "originals/" + input.KBID + "/" + documentID + "-" + hashString[:16] + ext
	parsed, err := url.Parse(global.PDLConfig.MinIOEndpoint)
	if err != nil || parsed.Host == "" {
		return nil, ErrUploadRejected
	}
	client, err := minio.New(parsed.Host, &minio.Options{Creds: credentials.NewStaticV4(global.PDLConfig.MinIOAccessKey, global.PDLConfig.MinIOSecretKey, ""), Secure: parsed.Scheme == "https"})
	if err != nil {
		return nil, err
	}
	_, err = client.PutObject(ctx, global.PDLConfig.MinIOBucket, objectKey, bytes.NewReader(input.Content), int64(len(input.Content)), minio.PutObjectOptions{ContentType: input.MimeType})
	if err != nil {
		return nil, err
	}
	registration, err := aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken).RegisterDocument(ctx, input.RequestID, aiclient.DocumentRegistrationRequest{
		ID: documentID, KBID: input.KBID, ObjectKey: objectKey, Filename: input.Filename,
		MimeType: input.MimeType, ContentHash: hashString, SizeBytes: len(input.Content), IdempotencyKey: key,
	})
	if err != nil {
		removeErr := client.RemoveObject(ctx, global.PDLConfig.MinIOBucket, objectKey, minio.RemoveObjectOptions{ForceDelete: true})
		if removeErr != nil {
			payload, _ := json.Marshal(map[string]string{"bucket": global.PDLConfig.MinIOBucket, "object_key": objectKey})
			_ = global.DB.Create(&models.CompensationTask{ID: uuid.NewString(), Type: "upload_orphan_cleanup", ObjectID: objectKey, Payload: string(payload), Status: "pending", MaxAttempts: 3, RequestID: input.RequestID, LastError: removeErr.Error(), CreatedAt: time.Now().UTC(), UpdatedAt: time.Now().UTC()}).Error
		}
		return nil, err
	}
	return registration, nil
}

func (s *DocumentService) UploadVersion(ctx context.Context, input DocumentUploadInput) (*aiclient.DocumentRegistrationResponse, error) {
	info, err := s.client().Document(ctx, input.DocumentID, input.RequestID)
	if err != nil {
		return nil, err
	}
	input.KBID = info.KBID
	admin, err := (&KnowledgeService{}).isAdmin(input.UserID)
	if err != nil {
		return nil, err
	}
	if _, _, err := (&KnowledgeService{}).authorize(input.KBID, input.UserID, admin, "kb_admin", "editor"); err != nil {
		return nil, err
	}
	key := strings.TrimSpace(input.IdempotencyKey)
	if key == "" {
		key = uuid.NewString()
	}
	if len(key) < 8 || len(key) > 128 {
		return nil, ErrUploadRejected
	}
	ext := strings.ToLower(filepath.Ext(input.Filename))
	hash := sha256.Sum256(input.Content)
	hashString := hex.EncodeToString(hash[:])
	uploadID := uuid.NewSHA1(uuid.NameSpaceURL, []byte(info.KBID+":"+input.DocumentID+":version:"+key)).String()
	objectKey := "originals/" + info.KBID + "/" + info.ID + "-" + uploadID + "-" + hashString[:16] + ext
	parsed, err := url.Parse(global.PDLConfig.MinIOEndpoint)
	if err != nil || parsed.Host == "" {
		return nil, ErrUploadRejected
	}
	client, err := minio.New(parsed.Host, &minio.Options{Creds: credentials.NewStaticV4(global.PDLConfig.MinIOAccessKey, global.PDLConfig.MinIOSecretKey, ""), Secure: parsed.Scheme == "https"})
	if err != nil {
		return nil, err
	}
	_, err = client.PutObject(ctx, global.PDLConfig.MinIOBucket, objectKey, bytes.NewReader(input.Content), int64(len(input.Content)), minio.PutObjectOptions{ContentType: input.MimeType})
	if err != nil {
		return nil, err
	}
	registration, err := s.client().CreateDocumentVersion(ctx, input.DocumentID, input.RequestID, aiclient.DocumentVersionRequest{
		ObjectKey: objectKey, Filename: input.Filename, MimeType: input.MimeType,
		ContentHash: hashString, SizeBytes: len(input.Content), IdempotencyKey: key,
	})
	if err != nil {
		removeErr := client.RemoveObject(ctx, global.PDLConfig.MinIOBucket, objectKey, minio.RemoveObjectOptions{ForceDelete: true})
		if removeErr != nil {
			payload, _ := json.Marshal(map[string]string{"bucket": global.PDLConfig.MinIOBucket, "object_key": objectKey})
			_ = global.DB.Create(&models.CompensationTask{ID: uuid.NewString(), Type: "upload_orphan_cleanup", ObjectID: objectKey, Payload: string(payload), Status: "pending", MaxAttempts: 3, RequestID: input.RequestID, LastError: removeErr.Error(), CreatedAt: time.Now().UTC(), UpdatedAt: time.Now().UTC()}).Error
		}
		return nil, err
	}
	return registration, nil
}

func (s *DocumentService) client() *aiclient.Client {
	return aiclient.New(global.PDLConfig.AIInternalURL, global.PDLConfig.ServiceToken)
}

func (s *DocumentService) authorizeDocument(ctx context.Context, documentID string, userID uint, requestID string, roles ...string) error {
	info, err := s.client().Document(ctx, documentID, requestID)
	if err != nil {
		return err
	}
	admin, err := (&KnowledgeService{}).isAdmin(userID)
	if err != nil {
		return err
	}
	_, _, err = (&KnowledgeService{}).authorize(info.KBID, userID, admin, roles...)
	return err
}

type DocumentOriginalContent struct {
	Info     *aiclient.DocumentInfo
	Content  []byte
	Filename string
	MimeType string
	Version  int
}

func (s *DocumentService) Original(ctx context.Context, documentID string, userID uint, requestID string, version int) (*DocumentOriginalContent, error) {
	info, err := s.client().Document(ctx, documentID, requestID)
	if err != nil {
		return nil, err
	}
	if !info.Enabled || info.Status != "ready" {
		return nil, ErrKnowledgeForbidden
	}
	admin, err := (&KnowledgeService{}).isAdmin(userID)
	if err != nil {
		return nil, err
	}
	if _, _, err := (&KnowledgeService{}).authorize(info.KBID, userID, admin, "kb_admin", "editor", "reader"); err != nil {
		return nil, err
	}
	payload, err := s.client().DocumentOriginal(ctx, documentID, requestID, version)
	if err != nil {
		return nil, err
	}
	filename := payload.Filename
	if filename == "" {
		filename = info.Filename
	}
	mimeType := payload.MimeType
	if mimeType == "" {
		mimeType = info.MimeType
	}
	return &DocumentOriginalContent{Info: info, Content: payload.Content, Filename: filename, MimeType: mimeType, Version: payload.Version}, nil
}

func (s *DocumentService) Parsing(ctx context.Context, documentID string, userID uint, requestID string, version int) (*aiclient.DocumentParsingResponse, error) {
	if err := s.authorizeDocument(ctx, documentID, userID, requestID, "kb_admin", "editor", "reader"); err != nil {
		return nil, err
	}
	return s.client().DocumentParsing(ctx, documentID, requestID, version)
}

func (s *DocumentService) List(ctx context.Context, kbID string, userID uint, requestID string) (any, error) {
	admin, err := (&KnowledgeService{}).isAdmin(userID)
	if err != nil {
		return nil, err
	}
	if _, _, err := (&KnowledgeService{}).authorize(kbID, userID, admin, "kb_admin", "editor", "reader"); err != nil {
		return nil, err
	}
	return s.client().Documents(ctx, kbID, requestID)
}

func (s *DocumentService) Reindex(ctx context.Context, documentID string, userID uint, requestID string) (*aiclient.JobInfo, error) {
	if err := s.authorizeDocument(ctx, documentID, userID, requestID, "kb_admin", "editor"); err != nil {
		return nil, err
	}
	return s.client().Reindex(ctx, documentID, requestID)
}

func (s *DocumentService) SetEnabled(ctx context.Context, documentID string, userID uint, requestID string, enabled bool) error {
	if err := s.authorizeDocument(ctx, documentID, userID, requestID, "kb_admin", "editor"); err != nil {
		return err
	}
	return s.client().SetEnabled(ctx, documentID, requestID, enabled)
}

func (s *DocumentService) DeleteDocument(ctx context.Context, documentID string, userID uint, requestID string) (map[string]any, error) {
	if err := s.authorizeDocument(ctx, documentID, userID, requestID, "kb_admin"); err != nil {
		return nil, err
	}
	return s.client().DeleteDocument(ctx, documentID, requestID)
}

func (s *DocumentService) DeleteKnowledgeBase(ctx context.Context, kbID string, userID uint, requestID string) error {
	admin, err := (&KnowledgeService{}).isAdmin(userID)
	if err != nil {
		return err
	}
	if _, _, err := (&KnowledgeService{}).authorize(kbID, userID, admin, "kb_admin"); err != nil {
		return err
	}
	if err := s.client().DeleteKnowledgeBase(ctx, kbID, requestID); err != nil {
		_ = global.DB.Model(&models.KnowledgeBase{}).Where("id = ?", kbID).Update("status", "deleting").Error
		payload, _ := json.Marshal(map[string]string{"kb_id": kbID})
		_ = global.DB.Create(&models.CompensationTask{ID: uuid.NewString(), Type: "kb_delete", ObjectID: kbID, Payload: string(payload), Status: "pending", MaxAttempts: 3, RequestID: requestID, LastError: err.Error(), CreatedAt: time.Now().UTC(), UpdatedAt: time.Now().UTC()}).Error
		return err
	}
	return (&KnowledgeService{}).Delete(kbID, userID)
}

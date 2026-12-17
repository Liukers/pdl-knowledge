package v1

import (
	"archive/zip"
	"bytes"
	"errors"
	"go-vue-admin/internal/aiclient"
	"go-vue-admin/internal/contract"
	v1 "go-vue-admin/services/v1"
	"io"
	"mime"
	"net/http"
	"path/filepath"
	"strconv"
	"strings"
	"unicode/utf8"

	"github.com/gin-gonic/gin"
	"github.com/google/uuid"
)

type DocumentApi struct{ service v1.DocumentService }

func (a *DocumentApi) Upload(c *gin.Context) {
	kbID, ok := knowledgeID(c)
	if !ok {
		return
	}
	filename, mediaType, content, ok := validatedUpload(c)
	if !ok {
		return
	}
	result, err := a.service.Upload(c.Request.Context(), v1.DocumentUploadInput{
		KBID: kbID, UserID: knowledgeUserID(c), Filename: filename, MimeType: mediaType,
		Content: content, IdempotencyKey: c.GetHeader("Idempotency-Key"), RequestID: c.GetString("requestId"),
	})
	if err != nil {
		if errors.Is(err, v1.ErrUploadRejected) {
			contract.WriteError(c, 400, "UPLOAD_REJECTED", "上传参数不合格")
			return
		}
		var upstream *aiclient.Error
		if errors.As(err, &upstream) {
			contract.WriteError(c, upstream.StatusCode, upstream.Code, upstream.Message)
			return
		}
		knowledgeError(c, err)
		return
	}
	c.Set("auditObjectId", result.DocumentID)
	c.JSON(http.StatusOK, result)
}

func (a *DocumentApi) UploadVersion(c *gin.Context) {
	id, ok := documentID(c)
	if !ok {
		return
	}
	filename, mediaType, content, ok := validatedUpload(c)
	if !ok {
		return
	}
	result, err := a.service.UploadVersion(c.Request.Context(), v1.DocumentUploadInput{
		DocumentID: id, UserID: knowledgeUserID(c), Filename: filename, MimeType: mediaType,
		Content: content, IdempotencyKey: c.GetHeader("Idempotency-Key"), RequestID: c.GetString("requestId"),
	})
	if err != nil {
		lifecycleError(c, err)
		return
	}
	c.Set("auditObjectId", id)
	c.JSON(http.StatusOK, result)
}

func validatedUpload(c *gin.Context) (string, string, []byte, bool) {
	c.Request.Body = http.MaxBytesReader(c.Writer, c.Request.Body, 21<<20)
	rawBody, err := io.ReadAll(c.Request.Body)
	if err != nil || unsafeUploadDisposition(rawBody) {
		contract.WriteError(c, 400, "UPLOAD_REJECTED", "上传请求或文件名不合法")
		return "", "", nil, false
	}
	c.Request.Body = io.NopCloser(bytes.NewReader(rawBody))
	header, err := c.FormFile("file")
	if err != nil {
		contract.WriteError(c, 400, "UPLOAD_REJECTED", "缺少上传文件或请求过大")
		return "", "", nil, false
	}
	if header.Size > 20<<20 {
		contract.WriteError(c, 400, "UPLOAD_REJECTED", "单文件不能超过 20 MB")
		return "", "", nil, false
	}
	filename := header.Filename
	if filename == "" || filename == "." || filename == ".." || strings.Contains(filename, "..") || strings.ContainsAny(filename, "/\\") || filepath.Base(filename) != filename {
		contract.WriteError(c, 400, "UPLOAD_REJECTED", "文件名不合法")
		return "", "", nil, false
	}
	ext := strings.ToLower(filepath.Ext(filename))
	mediaType, _, err := mime.ParseMediaType(header.Header.Get("Content-Type"))
	if err != nil || !supportedUploadType(ext, mediaType) {
		contract.WriteError(c, 400, "UPLOAD_REJECTED", "扩展名或 MIME 不支持")
		return "", "", nil, false
	}
	file, err := header.Open()
	if err != nil {
		contract.WriteError(c, 400, "UPLOAD_REJECTED", "无法读取文件")
		return "", "", nil, false
	}
	defer file.Close()
	content, err := io.ReadAll(io.LimitReader(file, 20<<20+1))
	if err != nil || len(content) > 20<<20 {
		contract.WriteError(c, 400, "UPLOAD_REJECTED", "文件读取失败或超过限制")
		return "", "", nil, false
	}
	if !validUploadContent(ext, content) {
		contract.WriteError(c, 400, "UPLOAD_REJECTED", "文件内容与声明格式不符")
		return "", "", nil, false
	}
	return filename, mediaType, content, true
}

func unsafeUploadDisposition(body []byte) bool {
	for _, line := range strings.Split(string(body), "\n") {
		lower := strings.ToLower(line)
		if !strings.Contains(lower, "content-disposition:") || !strings.Contains(lower, "filename=") {
			continue
		}
		if strings.Contains(line, "..") || strings.Contains(line, "\\") || strings.Contains(lower, "filename=\"/") {
			return true
		}
	}
	return false
}

func supportedUploadType(ext, mediaType string) bool {
	switch ext {
	case ".md":
		return mediaType == "text/markdown" || mediaType == "text/plain"
	case ".txt":
		return mediaType == "text/plain"
	case ".docx":
		return mediaType == "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
	case ".pdf":
		return mediaType == "application/pdf"
	default:
		return false
	}
}

func validUploadContent(ext string, content []byte) bool {
	switch ext {
	case ".md", ".txt":
		return utf8.Valid(content) && !bytes.ContainsRune(content, '\x00') && strings.HasPrefix(http.DetectContentType(content), "text/plain")
	case ".pdf":
		return bytes.HasPrefix(content, []byte("%PDF-"))
	case ".docx":
		reader, err := zip.NewReader(bytes.NewReader(content), int64(len(content)))
		if err != nil {
			return false
		}
		for _, file := range reader.File {
			if file.Name == "word/document.xml" {
				return true
			}
		}
	}
	return false
}

func lifecycleError(c *gin.Context, err error) {
	var upstream *aiclient.Error
	if errors.As(err, &upstream) {
		contract.WriteError(c, upstream.StatusCode, upstream.Code, upstream.Message)
		return
	}
	knowledgeError(c, err)
}

func documentID(c *gin.Context) (string, bool) {
	id := c.Param("documentId")
	if _, err := uuid.Parse(id); err != nil {
		contract.WriteError(c, 400, "VALIDATION_FAILED", "文档 ID 格式错误")
		return "", false
	}
	return id, true
}

func (a *DocumentApi) List(c *gin.Context) {
	kbID, ok := knowledgeID(c)
	if !ok {
		return
	}
	result, err := a.service.List(c.Request.Context(), kbID, knowledgeUserID(c), c.GetString("requestId"))
	if err != nil {
		lifecycleError(c, err)
		return
	}
	c.JSON(200, result)
}

func (a *DocumentApi) Original(c *gin.Context) {
	id, ok := documentID(c)
	if !ok {
		return
	}
	version := 0
	if rawVersion := c.Query("version"); rawVersion != "" {
		parsed, err := strconv.Atoi(rawVersion)
		if err != nil || parsed < 1 {
			contract.WriteError(c, http.StatusBadRequest, "VALIDATION_FAILED", "文档版本无效")
			return
		}
		version = parsed
	}
	result, err := a.service.Original(c.Request.Context(), id, knowledgeUserID(c), c.GetString("requestId"), version)
	if err != nil {
		lifecycleError(c, err)
		return
	}
	disposition := "inline"
	ext := strings.ToLower(filepath.Ext(result.Filename))
	if ext == ".docx" || c.Query("download") == "1" {
		disposition = "attachment"
	}
	c.Header("Cache-Control", "private, no-store")
	c.Header("X-Content-Type-Options", "nosniff")
	c.Header("Content-Security-Policy", "sandbox")
	c.Header("Content-Disposition", mime.FormatMediaType(disposition, map[string]string{"filename": result.Filename}))
	c.Data(http.StatusOK, result.MimeType, result.Content)
}

func (a *DocumentApi) Parsing(c *gin.Context) {
	id, ok := documentID(c)
	if !ok {
		return
	}
	version := 0
	if rawVersion := c.Query("version"); rawVersion != "" {
		parsed, err := strconv.Atoi(rawVersion)
		if err != nil || parsed < 1 {
			contract.WriteError(c, http.StatusBadRequest, "VALIDATION_FAILED", "文档版本无效")
			return
		}
		version = parsed
	}
	result, err := a.service.Parsing(c.Request.Context(), id, knowledgeUserID(c), c.GetString("requestId"), version)
	if err != nil {
		lifecycleError(c, err)
		return
	}
	c.Header("Cache-Control", "private, no-store")
	c.JSON(http.StatusOK, result)
}

func (a *DocumentApi) Reindex(c *gin.Context) {
	id, ok := documentID(c)
	if !ok {
		return
	}
	result, err := a.service.Reindex(c.Request.Context(), id, knowledgeUserID(c), c.GetString("requestId"))
	if err != nil {
		lifecycleError(c, err)
		return
	}
	c.Set("auditObjectId", id)
	c.JSON(200, result)
}

func (a *DocumentApi) Enabled(c *gin.Context) {
	id, ok := documentID(c)
	if !ok {
		return
	}
	var req struct {
		Enabled *bool `json:"enabled"`
	}
	if err := c.ShouldBindJSON(&req); err != nil || req.Enabled == nil {
		contract.WriteError(c, 400, "VALIDATION_FAILED", "enabled 必须为布尔值")
		return
	}
	if err := a.service.SetEnabled(c.Request.Context(), id, knowledgeUserID(c), c.GetString("requestId"), *req.Enabled); err != nil {
		lifecycleError(c, err)
		return
	}
	c.Set("auditObjectId", id)
	c.JSON(200, gin.H{"id": id, "enabled": *req.Enabled})
}

func (a *DocumentApi) Delete(c *gin.Context) {
	id, ok := documentID(c)
	if !ok {
		return
	}
	result, err := a.service.DeleteDocument(c.Request.Context(), id, knowledgeUserID(c), c.GetString("requestId"))
	if err != nil {
		lifecycleError(c, err)
		return
	}
	c.Set("auditObjectId", id)
	c.JSON(200, result)
}

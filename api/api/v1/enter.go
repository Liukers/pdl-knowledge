package v1

import (
	"go-vue-admin/services/v1"
)

type ApiGroup struct {
	SystemUserApi
	SystemRoleApi
	SystemLogApi
	SystemSettingApi
	SystemCaptchaApi
	SystemOnlineApi
	SystemUploadApi
	SystemConfigApi
	SystemDictApi
	SystemMonitorApi
	KnowledgeApi
	KnowledgeBaseApi
	DocumentApi
	ConversationApi
	ChatApi
	CitationApi
	EvaluationApi
	ObservabilityApi
	FeedbackApi
	AuditApi
}

var (
	systemUserService    = v1.ServiceGroupApp.SystemUserService
	systemRoleService    = v1.ServiceGroupApp.SystemRoleService
	systemLogService     = v1.ServiceGroupApp.SystemLogService
	systemSettingService = v1.ServiceGroupApp.SystemSettingService
	systemOnlineService  = v1.ServiceGroupApp.SystemOnlineService
	systemConfigService  = v1.ServiceGroupApp.SystemConfigService
	systemDictService    = v1.ServiceGroupApp.SystemDictService
)

var ApiGroupApp = new(ApiGroup)

package middleware

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"

	"go-vue-admin/conf"
	"go-vue-admin/global"
	"go-vue-admin/models"
	"go-vue-admin/util"

	"github.com/gin-gonic/gin"
)

func TestPDLJWTAuth(t *testing.T) {
	db := setupBlacklistDB(t)
	if err := db.AutoMigrate(&models.SystemRole{}, &models.SystemUser{}); err != nil {
		t.Fatalf("创建认证表失败: %v", err)
	}
	role := models.SystemRole{RoleName: "reader", RoleCode: "reader", Status: 1}
	if err := db.Create(&role).Error; err != nil {
		t.Fatalf("创建角色失败: %v", err)
	}
	user := models.SystemUser{Username: "pdl-user", Password: "hash", RoleID: role.ID, Status: 1}
	if err := db.Create(&user).Error; err != nil {
		t.Fatalf("创建用户失败: %v", err)
	}
	path := filepath.Join(t.TempDir(), "setting.yaml")
	config := "system:\n  casbin-config: ''\njwt:\n  signing-key: test-jwt-secret-0123456789abcdef\n  issuer: pdl-test\n"
	if err := os.WriteFile(path, []byte(config), 0o600); err != nil {
		t.Fatalf("写入测试配置失败: %v", err)
	}
	if _, err := conf.InitConfig(path); err != nil {
		t.Fatalf("加载测试配置失败: %v", err)
	}

	gin.SetMode(gin.TestMode)
	router := gin.New()
	router.Use(PDLRequestID(), PDLJWTAuth())
	router.GET("/protected", func(c *gin.Context) { c.JSON(http.StatusOK, gin.H{"status": "ok"}) })

	for _, test := range []struct {
		name  string
		token string
	}{
		{name: "missing"},
		{name: "invalid", token: "not-a-jwt"},
	} {
		t.Run(test.name, func(t *testing.T) {
			req := httptest.NewRequest(http.MethodGet, "/protected", nil)
			if test.token != "" {
				req.Header.Set("Authorization", "Bearer "+test.token)
			}
			resp := httptest.NewRecorder()
			router.ServeHTTP(resp, req)
			if resp.Code != http.StatusUnauthorized {
				t.Fatalf("应返回 401，实际 %d", resp.Code)
			}
			var body map[string]string
			if err := json.Unmarshal(resp.Body.Bytes(), &body); err != nil {
				t.Fatalf("解析错误响应失败: %v", err)
			}
			if body["code"] != "UNAUTHORIZED" || body["request_id"] == "" {
				t.Fatalf("统一错误响应异常: %v", body)
			}
		})
	}

	jwt := util.NewJWT()
	token, err := jwt.CreateToken(jwt.CreateAccessClaims(util.CustomClaims{UserID: user.ID, Username: user.Username, RoleID: role.ID}))
	if err != nil {
		t.Fatalf("签发 token 失败: %v", err)
	}
	req := httptest.NewRequest(http.MethodGet, "/protected", nil)
	req.Header.Set("Authorization", "Bearer "+token)
	req.Header.Set("X-Request-ID", "11111111-1111-1111-1111-111111111111")
	resp := httptest.NewRecorder()
	router.ServeHTTP(resp, req)
	if resp.Code != http.StatusOK || resp.Header().Get("X-Request-ID") != req.Header.Get("X-Request-ID") {
		t.Fatalf("有效 JWT 应成功并透传 request_id，状态=%d", resp.Code)
	}
	if global.DB == nil {
		t.Fatal("测试数据库未初始化")
	}
}

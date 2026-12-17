package conf_test

import (
	"strings"
	"testing"

	"go-vue-admin/conf"
)

func setValidPDLEnv(t *testing.T) {
	t.Helper()
	t.Setenv("PDL_MYSQL_DSN", "pdl:mysql-test-password@tcp(127.0.0.1:13306)/pdl_knowledge")
	t.Setenv("PDL_SERVICE_TOKEN", "test-service-token-0123456789abcdef")
	t.Setenv("PDL_JWT_SECRET", "test-jwt-secret-0123456789abcdef")
}

func TestLoadPDLConfigFromEnv(t *testing.T) {
	setValidPDLEnv(t)
	config, err := conf.LoadPDLConfigFromEnv()
	if err != nil {
		t.Fatalf("加载配置失败: %v", err)
	}
	if config.MySQLDSN == "" || config.ServiceToken == "" || config.JWTSecret == "" {
		t.Fatal("有效环境变量未完整加载")
	}
}

func TestLoadPDLConfigRequiresEnvironment(t *testing.T) {
	for _, missing := range []string{"PDL_MYSQL_DSN", "PDL_SERVICE_TOKEN", "PDL_JWT_SECRET"} {
		t.Run(missing, func(t *testing.T) {
			setValidPDLEnv(t)
			t.Setenv(missing, "")
			_, err := conf.LoadPDLConfigFromEnv()
			if err == nil || !strings.Contains(err.Error(), missing) {
				t.Fatalf("缺少 %s 时应返回明确错误，实际: %v", missing, err)
			}
		})
	}
}

func TestLoadPDLConfigErrorDoesNotExposeValues(t *testing.T) {
	setValidPDLEnv(t)
	t.Setenv("PDL_MYSQL_DSN", "pdl:do-not-expose-this-password@tcp(localhost:3306)/pdl")
	t.Setenv("PDL_SERVICE_TOKEN", "")
	_, err := conf.LoadPDLConfigFromEnv()
	if err == nil {
		t.Fatal("缺少服务令牌时应失败")
	}
	if strings.Contains(err.Error(), "do-not-expose-this-password") {
		t.Fatalf("配置错误泄露了 DSN 密码: %v", err)
	}
}

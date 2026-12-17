package conf

import (
	"fmt"
	"os"
	"strconv"
	"strings"
)

type PDLConfig struct {
	MySQLDSN             string
	ServiceToken         string
	JWTSecret            string
	AIInternalURL        string
	MinIOEndpoint        string
	MinIOAccessKey       string
	MinIOSecretKey       string
	MinIOBucket          string
	UploadMaxConcurrency int
}

func LoadPDLConfigFromEnv() (*PDLConfig, error) {
	values := make(map[string]string)
	missing := make([]string, 0)
	for _, name := range []string{"PDL_MYSQL_DSN", "PDL_SERVICE_TOKEN", "PDL_JWT_SECRET"} {
		value := strings.TrimSpace(os.Getenv(name))
		if value == "" {
			missing = append(missing, name)
			continue
		}
		values[name] = value
	}
	if len(missing) > 0 {
		return nil, fmt.Errorf("缺少必需环境变量: %s", strings.Join(missing, ", "))
	}
	if len(values["PDL_SERVICE_TOKEN"]) < 32 {
		return nil, fmt.Errorf("PDL_SERVICE_TOKEN 至少需要 32 个字符")
	}
	if len(values["PDL_JWT_SECRET"]) < 32 {
		return nil, fmt.Errorf("PDL_JWT_SECRET 至少需要 32 个字符")
	}
	aiInternalURL := strings.TrimSpace(os.Getenv("PDL_AI_INTERNAL_URL"))
	if aiInternalURL == "" {
		aiInternalURL = "http://127.0.0.1:18000"
	}
	uploadMaxConcurrency := 2
	if value := strings.TrimSpace(os.Getenv("PDL_UPLOAD_MAX_CONCURRENCY")); value != "" {
		parsed, err := strconv.Atoi(value)
		if err != nil || parsed < 1 || parsed > 8 {
			return nil, fmt.Errorf("PDL_UPLOAD_MAX_CONCURRENCY 必须在 1 到 8 之间")
		}
		uploadMaxConcurrency = parsed
	}
	return &PDLConfig{
		MySQLDSN:             values["PDL_MYSQL_DSN"],
		ServiceToken:         values["PDL_SERVICE_TOKEN"],
		JWTSecret:            values["PDL_JWT_SECRET"],
		AIInternalURL:        aiInternalURL,
		MinIOEndpoint:        strings.TrimSpace(os.Getenv("PDL_MINIO_ENDPOINT")),
		MinIOAccessKey:       strings.TrimSpace(os.Getenv("PDL_MINIO_ACCESS_KEY")),
		MinIOSecretKey:       strings.TrimSpace(os.Getenv("PDL_MINIO_SECRET_KEY")),
		MinIOBucket:          strings.TrimSpace(os.Getenv("PDL_MINIO_BUCKET")),
		UploadMaxConcurrency: uploadMaxConcurrency,
	}, nil
}

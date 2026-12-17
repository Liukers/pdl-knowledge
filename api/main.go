package main

import (
	"context"
	"fmt"
	"go-vue-admin/conf"
	"go-vue-admin/core"
	"go-vue-admin/docs"
	"go-vue-admin/flag"
	"go-vue-admin/global"
	"go-vue-admin/middleware"
	"go-vue-admin/models"
	"go-vue-admin/models/constants"
	"go-vue-admin/router/v1"
	servicesv1 "go-vue-admin/services/v1"
	"go-vue-admin/util"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"github.com/gin-gonic/gin"
	"github.com/sirupsen/logrus"
)

// @title PDL Knowledge API
// @version 1.0.0
// @description PDL Knowledge 私有化知识库问答 API：权限隔离、文档索引、检索问答、真实引用和评测。
// @contact.name Liukers
// @contact.url https://github.com/liukers/pdl-knowledge
// @license.name MulanPSL-2.0
// @license.url https://github.com/liukers/pdl-knowledge/blob/main/LICENSE
// @securityDefinitions.apikey BearerAuth
// @in header
// @name Authorization
// @description 输入格式：Bearer {accessToken}

func main() {
	opt := flag.Parse()
	if opt.Help {
		flag.Usage()
		return
	}

	// 初始化配置（必须在数据库初始化之前）
	core.InitConf("./setting.yaml")
	pdlConfig, err := conf.LoadPDLConfigFromEnv()
	if err != nil {
		logrus.Fatalf("加载 PDL 环境配置失败: %v", err)
	}
	global.PDLConfig = pdlConfig
	global.Config.JWT.SigningKey = pdlConfig.JWTSecret

	core.InitLogrus()
	global.Log.Info("日志初始化成功")

	// 配置安全检查（弱密钥/弱密码告警，release模式下命中弱JWT密钥将拒绝启动）
	core.CheckConfigSecurity()

	core.InitValidator()
	global.Log.Info("验证器初始化成功")

	global.DB = core.InitGorm()
	if global.DB == nil {
		global.Log.Fatal("数据库连接失败，请检查配置文件中的数据库配置")
	}
	global.Log.Info("数据库连接成功")

	// 数据库命令只加载迁移所需组件，避免空库在迁移前启动完整服务。
	if opt.ResetDB {
		if err := flag.ResetDB(); err != nil {
			global.Log.Fatalf("数据库重置失败: %v", err)
		}
		return
	}
	if opt.DB {
		if err := flag.MigrateDB(); err != nil {
			global.Log.Fatalf("数据库初始化失败: %v", err)
		}
		return
	}

	// 初始化token黑名单表（失败即退出，黑名单不可用时不应继续运行）
	if err := middleware.InitTokenBlacklistTable(); err != nil {
		global.Log.Fatalf("初始化token黑名单表失败: %v", err)
	}

	// 登录会话表随版本新增，启动时幂等建表：
	// 避免老库未执行 -db 迁移时登录写会话报错（AutoMigrate 只增不删，安全可重复）
	if err := global.DB.AutoMigrate(&models.SystemLoginSession{}); err != nil {
		global.Log.Fatalf("初始化登录会话表失败: %v", err)
	}

	// 通用配置表与内置键启动兜底（老库未跑 -db 时开关读取不至于落空，幂等）
	if err := global.DB.AutoMigrate(&models.SystemConfig{}); err != nil {
		global.Log.Fatalf("初始化参数配置表失败: %v", err)
	}
	if err := servicesv1.EnsureBuiltinConfigs(global.DB); err != nil {
		global.Log.Errorf("内置配置键初始化失败: %v", err)
	}

	// 数据字典表与内置字典启动兜底（幂等）
	if err := global.DB.AutoMigrate(&models.SystemDictType{}, &models.SystemDictData{}); err != nil {
		global.Log.Fatalf("初始化数据字典失败: %v", err)
	}
	if err := servicesv1.EnsureBuiltinDicts(global.DB); err != nil {
		global.Log.Errorf("内置字典初始化失败: %v", err)
	}

	// 日志初始化早于数据库连接，启动时按默认天数清过一次；
	// DB 就绪后按参数配置 sys.log.retentionDays 再清一次（配置值小于默认值时补清）
	core.CleanExpiredLogs((&servicesv1.SystemConfigService{}).GetIntConfigClamped(constants.ConfigKeyLogRetentionDays, 30,
		constants.BuiltinConfigValueRules[constants.ConfigKeyLogRetentionDays].Min,
		constants.BuiltinConfigValueRules[constants.ConfigKeyLogRetentionDays].Max))

	// 鉴权组件不可用时继续运行会导致中间件nil指针panic，必须fail-fast
	global.Casbin = core.InitCasbin()
	if global.Casbin == nil {
		global.Log.Fatal("Casbin权限管理初始化失败，服务终止启动，请检查数据库连接及casbin配置")
	}
	global.Log.Info("Casbin权限管理初始化成功")

	if opt.ResetPwd {
		flag.ResetAdminPassword()
		os.Exit(0)
	}

	if global.Config.System.Mode == "release" {
		gin.SetMode(gin.ReleaseMode)
	}

	r := gin.Default()

	// 配置受信任的代理（生产环境应配置具体IP，开发环境设为nil禁用警告）
	// 参考: https://pkg.go.dev/github.com/gin-gonic/gin#readme-don-t-trust-all-proxies
	if global.Config.System.Mode == "release" {
		// 生产环境：配置你的反向代理服务器IP或CIDR
		r.SetTrustedProxies([]string{"127.0.0.1", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16"})
	} else {
		// 开发环境：禁用代理信任（消除警告）
		r.SetTrustedProxies(nil)
	}

	docs.InitSwagger(r)
	global.Log.Infof("Swagger 文档初始化成功，访问地址: http://localhost:%d/swagger/index.html", global.Config.System.Addr)

	v1.InitRouter(r)
	global.Log.Info("路由初始化成功")

	// 定期清理过期token黑名单并清扫过期刷新锁（每天一次）
	cleanupCtx, stopCleanup := context.WithCancel(context.Background())
	defer stopCleanup()
	go middleware.StartTokenBlacklistCleanup(cleanupCtx, 24*time.Hour)

	// 启动角色名缓存失效器，防止角色改名后操作日志长期展示旧名称
	util.StartRoleNameCacheInvalidator()

	addr := fmt.Sprintf(":%d", global.Config.System.Addr)
	srv := &http.Server{
		Addr:    addr,
		Handler: r,
	}

	// 在单独协程中监听，主协程等待退出信号
	go func() {
		global.Log.Infof("服务器启动成功，监听地址: %s", addr)
		if err := srv.ListenAndServe(); err != nil && err != http.ErrServerClosed {
			global.Log.Fatalf("服务器启动失败: %v", err)
		}
	}()

	// 等待中断信号，优雅停机
	quit := make(chan os.Signal, 1)
	signal.Notify(quit, syscall.SIGINT, syscall.SIGTERM)
	<-quit
	global.Log.Info("收到退出信号，正在优雅停机...")

	// 给在途请求最多10秒完成
	ctx, cancel := context.WithTimeout(context.Background(), 10*time.Second)
	defer cancel()
	if err := srv.Shutdown(ctx); err != nil {
		global.Log.Errorf("服务器优雅停机失败: %v", err)
	}

	// 等待日志队列消费完毕，避免进程退出时丢失日志
	servicesv1.WaitLoginLogsFlushed(3 * time.Second)
	middleware.WaitOperationLogsFlushed(3 * time.Second)

	global.Log.Info("服务器已安全退出")
}

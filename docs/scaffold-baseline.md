# 脚手架基线

## 来源

| 模块 | 上游仓库 | 上游提交 | 许可证 |
| --- | --- | --- | --- |
| `api/` | `https://github.com/Liukers/go-vue-admin-api` | `930c2b25557e27519b4098f0c390358ad7303f13` | MIT，见 `api/LICENSE` |
| `web/` | `https://github.com/Liukers/go-vue-admin-ui` | `6531a74236a138bf0b1d7cd0e5a71429db8a859c` | MIT，见 `web/LICENSE` |

上游仓库：

- API：`https://github.com/Liukers/go-vue-admin-api`
- UI：`https://github.com/Liukers/go-vue-admin-ui`

复制时两个源仓库均有未提交修改。本基线包含源工作区中的已跟踪文件、这些文件的当前修改，以及未被 Git 忽略的新测试文件；不只是上述提交的原始内容。PDL Knowledge 的脚手架基线提交是后续修改的完整对照基线。

未复制内容：嵌套 `.git`、本地 `.env*`、被 Git 忽略的依赖/构建/日志/上传/临时文件。`deploy/.env.example` 和 `web/.env.example` 是不含真实密钥的模板。

## 工具链

| 项目 | 锁定或要求 | 当前验收环境 |
| --- | --- | --- |
| Go | `go.mod` 为 Go 1.25.0 | Go 1.25.8 |
| Node | `.nvmrc` 为 22.20.0 | Node 22.20.0，使用 nvm |
| pnpm | `package.json` 要求 >=9，项目固定 10.32.1 | pnpm 10.32.1 |
| Python | `ai/pyproject.toml` 要求 >=3.12,<3.13 | Python 3.12.3，锁定依赖见 `ai/requirements.lock` |
| Docker | Engine >=24 | Engine 29.10.1 |
| Compose | v2 或兼容版本 | v5.8.1 |

依赖锁定文件为 `api/go.mod`、`api/go.sum`、`web/pnpm-lock.yaml`、`ai/pyproject.toml` 和 `ai/requirements.lock`。不使用未锁定版本替代这些基线。

## 保留的项目约定

- `api/AGENTS.md`：Go 分层、认证、RBAC、测试和配置约定。
- `web/AGENTS.md`：Vue、接口、权限、Element Plus 注册和测试约定。
- 两端错误码变更必须同步检查 `api/models/res/err_code.go` 与 `web/src/utils/errorCode.ts`。

## 脚手架基线验收命令

```bash
# API
cd api
gofmt -l .
go vet ./...
go test -race ./...
go build ./...

# Web
cd web
corepack pnpm install --frozen-lockfile
corepack pnpm typecheck
corepack pnpm test
corepack pnpm build
```

构建和测试产物不得作为源码提交。真实 Provider、数据库和业务 migration 不属于脚手架基线验收范围。

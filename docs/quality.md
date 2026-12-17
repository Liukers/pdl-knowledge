# 统一质量命令

当前阶段不启用云端 CI，本地使用统一入口：

```bash
scripts/quality.sh all
```

该命令执行 Go gofmt/vet/race test/build、Python Ruff/pytest、Web 冻结依赖安装、ESLint/Prettier/Stylelint、类型检查、单测和生产构建。Web 构建产物在质量命令结束时删除。

在已按 `docs/database-baseline.md` 准备真实 MySQL、PostgreSQL/pgvector、MinIO 的环境：

```bash
WITH_INTEGRATION=1 scripts/quality.sh all
```

额外执行空库与重复 migration、真实 Go↔AI/JWT/MinIO/PostgreSQL 链路和业务契约验收。集成测试不使用 SQLite 或纯 Mock 替代真实基础设施。

可单独运行：

```bash
scripts/quality.sh go-fmt
scripts/quality.sh go
scripts/quality.sh python-test
scripts/quality.sh python
scripts/quality.sh web
scripts/quality.sh migration
scripts/quality.sh integration
```

故障阻断验收：

安全套件 `tests/security/run.sh` 在受控本地环境运行 36 条真实越权、引用、取消和故障场景。真实 Provider 凭据只从本地 `deploy/.env` 或进程环境读取，不得写入 Git 或报告；不使用云端 CI Secrets。

质量故障注入和历史验收结果见 `docs/release.md`。公开质量入口不包含内部阶段聚合脚本。

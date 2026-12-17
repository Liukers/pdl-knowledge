# Embedding 向量空间、重建与回滚

## 数据边界

- `embedding_space` 记录 provider、模型、维度、generation、阈值、状态和失败原因。
- `document_version` 与 `document_chunk` 都关联 space；分块还冗余保存 generation，检索同时过滤两者。
- gen1/gen2 使用不同的部分 HNSW 索引。即使模型维度相同，也不共享或混写向量。
- 普通上传、重建和 Chat 使用数据库中唯一 `active` 空间，不使用候选模型环境变量直接查询旧向量。
- 评测运行冻结 space ID；候选评测只读该空间最新 ready 版本，不要求先激活。
- active 空间禁止原地重建。候选构建成功不修改当前文档版本，也不删除旧空间版本。

## 操作命令

```bash
cd ai
.venv/bin/python -m app.embedding_spaces list

# 创建并完整重建候选空间；默认不改变 active。
.venv/bin/python -m app.embedding_spaces rebuild \
  --generation 2 \
  --provider aliyun \
  --model text-embedding-v3 \
  --dimensions 1024

# 只有全部文档版本完整且状态 ready 才能激活。
.venv/bin/python -m app.embedding_spaces activate --generation 2

# 回滚使用同一事务激活函数，旧版本仍保留。
.venv/bin/python -m app.embedding_spaces activate --generation 1
```

首版 migration 只创建 gen1/gen2 的独立 HNSW 索引。增加 generation 3 前必须新增对应 migration，不能只插入新代次。

## 失败与质量门槛

- 任一文档失败时，候选空间标记 failed，后续任务明确中止，active 空间和旧 `current_version` 不变。
- 失败空间禁止激活；修复后重新执行 rebuild 会创建新文档版本。
- 切换前用相同金标准分别运行基线和候选，比较 Recall@5、拒答率、引用、首 Token/总延迟和 Chat/Embedding Token。
- 无增益或质量下降时保留旧 active，不为了“完成切换”而切换。
- 独立空间重建验收使用独立临时 PostgreSQL 数据库、真实 MinIO 对象前缀和真实 Provider，覆盖失败注入、双空间检索、30 条金标准双跑、激活和回滚；结果见 `docs/release.md`。

## 当前验证状态

- 向量空间重建已完成真实验收，发布摘要见 `docs/release.md`。
- migration `20261203_0009` 已回填 gen1 并通过重复升级；`20261203_0010` 记录评测 Token。
- 真实 v3/v4 全量摄取、失败保留旧空间、双空间检索、30 条金标准双跑、激活和回滚均通过。
- 本次候选 v3 没有 Recall 增益且 Chat Prompt 用量更高，因此默认继续使用 v4 gen1。
- Embedding 批次使用 8000 字符预算、单批最多 10 条和批次间 0.25 秒 pacing；429/5xx 使用指数退避并支持 Retry-After。

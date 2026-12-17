export const roleLabels: Record<string, string> = {
  system_admin: "系统管理员",
  kb_admin: "知识库管理员",
  editor: "编辑者",
  reader: "读者",
  guest: "访客"
};

export const documentStatusLabels: Record<string, string> = {
  active: "正常",
  uploaded: "已上传，待处理",
  queued: "等待处理",
  parsing: "正在解析",
  chunking: "正在切分",
  embedding: "正在生成向量",
  indexing: "正在写入索引",
  ready: "可用",
  failed: "处理失败",
  deleting: "正在删除",
  answered: "回答完成",
  no_evidence: "资料不足",
  cancelled: "已停止"
};

export const evaluationStatusLabels: Record<string, string> = {
  queued: "等待执行",
  running: "正在执行",
  done: "已完成",
  failed: "执行失败",
  cancelled: "已取消",
  success: "成功",
  forbidden: "已拒绝",
  helpful: "有用",
  not_helpful: "无用"
};

export function labelOf(map: Record<string, string>, value?: string | null) {
  return value ? (map[value] ?? value) : "—";
}

export function formatBytes(value?: number) {
  if (!value) return "0 B";
  if (value < 1024) return `${value} B`;
  if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`;
  return `${(value / 1024 / 1024).toFixed(1)} MB`;
}

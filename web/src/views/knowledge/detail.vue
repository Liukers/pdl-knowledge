<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from "vue";
import { useRoute } from "vue-router";
import {
  ElMessage,
  ElMessageBox,
  type UploadFile,
  type UploadInstance
} from "element-plus";
import {
  getKnowledgeBase,
  getMembers,
  saveMembers,
  listDocuments,
  uploadDocument,
  uploadDocumentVersion,
  reindexDocument,
  setDocumentEnabled,
  deleteDocument
} from "@/api/knowledge";
import type { DocumentInfo, KBMember, KnowledgeBase } from "@/api/knowledge";
import { getUserList } from "@/api/system";
import { useDocumentUpload } from "@/hooks/useDocumentUpload";
import PdlStatus from "@/components/PdlStatus/index.vue";
import PdlDocumentOriginal from "@/components/PdlDocumentOriginal/index.vue";
import PdlDocumentParsing from "@/components/PdlDocumentParsing/index.vue";
import RetrievalTest from "./retrieval-test.vue";
import {
  hasActiveDocuments,
  useDocumentPolling
} from "@/hooks/useDocumentPolling";
import {
  documentStatusLabels,
  formatBytes,
  labelOf,
  roleLabels
} from "@/utils/pdlDisplay";

defineOptions({ name: "KnowledgeDetail" });
const route = useRoute();
const id = String(route.params.id);
const kb = ref<KnowledgeBase>();
const loadError = ref("");
const members = ref<KBMember[]>([]);
const savedMembers = ref<KBMember[]>([]);
const users = ref<{ id: number; username: string; nickname: string }[]>([]);
const activeTab = ref("documents");
const canEdit = computed(() =>
  ["system_admin", "kb_admin", "editor"].includes(kb.value?.role ?? "")
);
const canAdmin = computed(() =>
  ["system_admin", "kb_admin"].includes(kb.value?.role ?? "")
);
const upload = useDocumentUpload();
const uploadControl = ref<UploadInstance>();
const uploadSection = ref<HTMLElement>();
const uploadTarget = ref<DocumentInfo>();
const uploadKey = ref("");
const uploadComplete = ref("");
const originalVisible = ref(false);
const originalDocumentID = ref("");
const originalFilename = ref("");
const parsingVisible = ref(false);
const parsingDocumentID = ref("");
const membersSaved = ref(false);
const membersSaving = ref(false);
const memberSaveError = ref("");
const polling = useDocumentPolling(async () => (await listDocuments(id)).items);
const activeDocumentCount = computed(
  () =>
    polling.documents.value.filter(item => hasActiveDocuments([item])).length
);
const membersDirty = computed(
  () => memberSnapshot(members.value) !== memberSnapshot(savedMembers.value)
);
const memberErrors = computed(() => {
  const counts = new Map<number, number>();
  members.value.forEach(member => {
    if (member.user_id)
      counts.set(member.user_id, (counts.get(member.user_id) ?? 0) + 1);
  });
  return members.value.map(member => {
    if (!member.user_id) return "请选择用户";
    if ((counts.get(member.user_id) ?? 0) > 1) return "同一用户只能添加一次";
    return "";
  });
});
const vUploadAccessibleName = {
  mounted(element: HTMLElement) {
    element
      .querySelector('input[type="file"]')
      ?.setAttribute("aria-label", "选择文档");
  }
};

function memberSnapshot(items: KBMember[]) {
  return JSON.stringify(
    items.map(item => ({ user_id: item.user_id, role: item.role }))
  );
}
function copyMembers(items: KBMember[]) {
  return items.map(item => ({ ...item }));
}
function rememberMembers(items: KBMember[]) {
  members.value = copyMembers(items);
  savedMembers.value = copyMembers(items);
}
function statusClass(document: DocumentInfo) {
  if (!document.enabled || document.status === "failed")
    return document.status === "failed" ? "is-failed" : "is-neutral";
  if (document.status === "ready") return "is-ready";
  if (["uploaded", "queued"].includes(document.status)) return "is-neutral";
  return hasActiveDocuments([document]) ? "is-active" : "is-neutral";
}
function statusLabel(document: DocumentInfo) {
  if (!document.enabled && document.status === "ready") return "已停用";
  return labelOf(documentStatusLabels, document.status);
}
async function load() {
  loadError.value = "";
  try {
    kb.value = await getKnowledgeBase(id);
    if (canAdmin.value) {
      const [memberResult, userResult] = await Promise.all([
        getMembers(id),
        getUserList({ page: 1, pageSize: 100 })
      ]);
      rememberMembers(memberResult.items);
      users.value = userResult.data.list;
    }
  } catch (cause) {
    loadError.value =
      cause instanceof Error ? cause.message : "知识库加载失败或无权限";
  }
}
function chooseFile(uploadFile: UploadFile) {
  if (!uploadFile.raw) return;
  upload.choose(uploadFile.raw);
  uploadKey.value = crypto.randomUUID();
  uploadComplete.value = "";
}
function clearFile() {
  upload.choose(null);
  uploadKey.value = "";
  uploadControl.value?.clearFiles();
}
function selectVersion(document: DocumentInfo) {
  uploadTarget.value = document;
  clearFile();
  nextTick(() => uploadSection.value?.scrollIntoView({ block: "start" }));
}
function cancelVersion() {
  uploadTarget.value = undefined;
  clearFile();
}
async function submitUpload() {
  const filename = upload.selectedFile.value?.name ?? "";
  const target = uploadTarget.value;
  const succeeded = await upload.submit(async file => {
    if (target) await uploadDocumentVersion(target.id, file, uploadKey.value);
    else await uploadDocument(id, file, uploadKey.value);
    await polling.refresh();
  });
  if (succeeded) {
    uploadComplete.value = filename;
    uploadTarget.value = undefined;
    uploadControl.value?.clearFiles();
    ElMessage.success(target ? "新版本已进入处理队列" : "文档已进入处理队列");
  }
}
function addMember() {
  membersSaved.value = false;
  memberSaveError.value = "";
  members.value.push({
    user_id: null,
    username: "",
    nickname: "",
    role: "reader"
  });
}
function cancelMembers() {
  members.value = copyMembers(savedMembers.value);
  memberSaveError.value = "";
  membersSaved.value = false;
}
async function persistMembers() {
  if (memberErrors.value.some(Boolean)) {
    memberSaveError.value = "请先修正成员行中的问题";
    return;
  }
  membersSaving.value = true;
  memberSaveError.value = "";
  try {
    const result = await saveMembers(id, members.value);
    rememberMembers(result.items);
    membersSaved.value = true;
    ElMessage.success("成员权限已生效");
  } catch (cause) {
    memberSaveError.value =
      cause instanceof Error ? cause.message : "成员保存失败，请重试";
  } finally {
    membersSaving.value = false;
  }
}
function openOriginal(document: DocumentInfo) {
  originalDocumentID.value = document.id;
  originalFilename.value = document.filename;
  originalVisible.value = true;
}
function openParsing(document: DocumentInfo) {
  parsingDocumentID.value = document.id;
  parsingVisible.value = true;
}
async function reindex(document: DocumentInfo) {
  await reindexDocument(document.id);
  ElMessage.success("重建任务已创建或复用");
  await polling.refresh();
}
async function toggle(document: DocumentInfo) {
  await setDocumentEnabled(document.id, !document.enabled);
  ElMessage.success(document.enabled ? "文档已启用" : "文档已停用");
  await polling.refresh();
}
async function remove(document: DocumentInfo) {
  await ElMessageBox.confirm(
    `确认删除文档“${document.filename}”？删除后不能再用于问答。`,
    "删除确认",
    { type: "warning" }
  );
  await deleteDocument(document.id);
  ElMessage.success("文档已删除");
  await polling.refresh();
}
onMounted(load);
</script>

<template>
  <div class="pdl-page">
    <div class="mobile-desktop-guide">
      <h1>此管理功能请在桌面端操作</h1>
      <p>上传和成员管理需要更大屏幕。</p>
      <el-button type="primary" @click="$router.push('/chat/workbench')">
        前往问答
      </el-button>
    </div>
    <el-alert
      v-if="loadError"
      type="error"
      :title="loadError"
      :closable="false"
    />
    <el-card v-else-if="kb" class="desktop-only">
      <template #header>
        <div class="pdl-page-header">
          <div>
            <h1>{{ kb.name }}</h1>
            <p class="pdl-page-description">
              {{ kb.description || "暂无说明" }} · 我的角色：{{
                labelOf(roleLabels, kb.role)
              }}
            </p>
          </div>
        </div>
      </template>
      <el-tabs v-model="activeTab">
        <el-tab-pane label="文档" name="documents">
          <div v-if="canEdit" ref="uploadSection" class="pdl-upload">
            <el-alert
              v-if="uploadTarget"
              type="info"
              :title="`正在为“${uploadTarget.filename}”上传新版本；成功后才会切换当前版本。`"
              :closable="false"
              class="mb-3"
            >
              <el-button link @click="cancelVersion">取消新版本上传</el-button>
            </el-alert>
            <el-upload
              ref="uploadControl"
              v-upload-accessible-name
              drag
              :auto-upload="false"
              accept=".md,.txt,.docx,.pdf"
              :show-file-list="false"
              :disabled="upload.uploading.value"
              :on-change="chooseFile"
            >
              <div class="pdl-upload-title">拖入文档，或点击选择</div>
              <div class="pdl-upload-hint">
                支持 MD、TXT、DOCX、文本型 PDF；单文件不超过 20 MB
              </div>
            </el-upload>
            <div v-if="upload.selectedFile.value" class="pdl-upload-file">
              <span class="pdl-upload-filename">
                {{ upload.selectedFile.value.name }} ·
                {{ formatBytes(upload.selectedFile.value.size) }}
              </span>
              <el-button
                aria-label="移除待上传文件"
                link
                :disabled="upload.uploading.value"
                @click="clearFile"
              >
                移除
              </el-button>
              <el-button
                aria-label="上传"
                type="primary"
                :loading="upload.uploading.value"
                @click="submitUpload"
              >
                {{ upload.uploading.value ? "正在上传" : "上传文档" }}
              </el-button>
            </div>
          </div>
          <el-alert
            v-if="uploadComplete"
            type="success"
            :title="`上传成功：${uploadComplete} 已上传，待处理。完成后即可用于问答。`"
            :closable="false"
            class="mb-3"
          />
          <el-alert
            v-if="upload.error.value"
            type="error"
            :title="`${upload.error.value}。已选择的文件保持不变，请重试。`"
            :closable="false"
            class="mb-3"
          />
          <el-alert
            v-if="polling.error.value"
            type="error"
            :title="`文档列表加载失败：${polling.error.value}`"
            :closable="false"
            class="mb-3"
          >
            <el-button link @click="polling.refresh">重新加载</el-button>
          </el-alert>
          <p
            v-if="activeDocumentCount"
            class="pdl-active-summary"
            aria-live="polite"
          >
            {{ activeDocumentCount }} 个文档正在处理，页面会自动更新状态。
          </p>
          <el-table
            v-loading="polling.loading.value"
            :data="polling.documents.value"
            empty-text="还没有文档。上传并完成处理后，即可在问答中使用。"
          >
            <el-table-column prop="filename" label="文件" min-width="180" />
            <el-table-column label="处理状态" width="160">
              <template #default="{ row }">
                <span class="pdl-document-status" :class="statusClass(row)">
                  {{ statusLabel(row) }}
                </span>
              </template>
            </el-table-column>
            <el-table-column
              prop="current_version"
              label="当前版本"
              width="90"
              align="right"
              header-align="right"
            />
            <el-table-column label="启用" width="100">
              <template #default="{ row }">
                <PdlStatus
                  :label="row.enabled ? '已启用' : '已停用'"
                  :tone="row.enabled ? 'success' : 'neutral'"
                />
              </template>
            </el-table-column>
            <el-table-column
              prop="failure_reason"
              label="失败原因与下一步"
              min-width="200"
              show-overflow-tooltip
            >
              <template #default="{ row }">
                {{ row.failure_reason || "—" }}
              </template>
            </el-table-column>
            <el-table-column
              label="操作"
              width="440"
              fixed="right"
              align="right"
              header-align="right"
            >
              <template #default="{ row }">
                <el-button link @click="openOriginal(row)">原文</el-button>
                <el-button link @click="openParsing(row)">解析预览</el-button>
                <el-button v-if="canEdit" link @click="selectVersion(row)">
                  新版本
                </el-button>
                <el-button v-if="canEdit" link @click="reindex(row)">
                  重建
                </el-button>
                <el-button v-if="canEdit" link @click="toggle(row)">
                  {{ row.enabled ? "停用" : "启用" }}
                </el-button>
                <el-button
                  v-if="canAdmin"
                  link
                  type="danger"
                  @click="remove(row)"
                >
                  删除
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </el-tab-pane>
        <el-tab-pane v-if="canEdit" label="检索测试" name="retrieval-test">
          <RetrievalTest :kb-id="id" />
        </el-tab-pane>
        <el-tab-pane v-if="canAdmin" label="成员" name="members">
          <div class="pdl-member-intro">
            <h2 class="pdl-section-title">成员权限</h2>
            <p>
              知识库管理员管理成员和文档；编辑者维护文档；读者提问并查看引用。
            </p>
          </div>
          <el-alert
            v-if="membersSaved && !membersDirty"
            type="success"
            title="成员权限已生效"
            :closable="false"
            class="mb-4"
          />
          <el-alert
            v-if="memberSaveError"
            type="error"
            :title="memberSaveError"
            :closable="false"
            class="mb-4"
          />
          <div
            v-for="(member, index) in members"
            :key="index"
            class="pdl-member-row"
          >
            <div class="pdl-member-fields">
              <el-select
                v-model="member.user_id"
                placeholder="选择用户"
                aria-label="成员用户"
                @change="membersSaved = false"
              >
                <el-option
                  v-for="user in users"
                  :key="user.id"
                  :label="user.nickname || user.username"
                  :value="user.id"
                />
              </el-select>
              <el-select
                v-model="member.role"
                aria-label="成员角色"
                @change="membersSaved = false"
              >
                <el-option label="知识库管理员" value="kb_admin" />
                <el-option label="编辑者" value="editor" />
                <el-option label="读者" value="reader" />
              </el-select>
              <el-button
                type="danger"
                link
                @click="
                  members.splice(index, 1);
                  membersSaved = false;
                "
              >
                移除
              </el-button>
            </div>
            <p v-if="memberErrors[index]" class="pdl-field-error" role="alert">
              {{ memberErrors[index] }}
            </p>
          </div>
          <el-button @click="addMember">添加成员</el-button>
          <div v-if="membersDirty" class="pdl-save-notice">
            <span>有未保存的成员变更</span>
            <div class="pdl-form-actions">
              <el-button :disabled="membersSaving" @click="cancelMembers">
                取消
              </el-button>
              <el-button
                type="primary"
                :loading="membersSaving"
                @click="persistMembers"
              >
                保存成员
              </el-button>
            </div>
          </div>
          <div v-else class="pdl-form-actions">
            <el-button
              type="primary"
              :loading="membersSaving"
              :disabled="!members.length"
              @click="persistMembers"
            >
              保存成员
            </el-button>
          </div>
        </el-tab-pane>
      </el-tabs>
    </el-card>
    <el-skeleton v-else :rows="6" animated />
    <PdlDocumentOriginal
      v-model="originalVisible"
      :document-id="originalDocumentID"
      :filename="originalFilename"
    />
    <PdlDocumentParsing
      v-model="parsingVisible"
      :document-id="parsingDocumentID"
    />
  </div>
</template>

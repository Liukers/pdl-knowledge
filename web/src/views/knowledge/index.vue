<script setup lang="ts">
import { onMounted, reactive, ref } from "vue";
import { useRouter } from "vue-router";
import { ElMessage, ElMessageBox } from "element-plus";
import {
  createKnowledgeBase,
  deleteKnowledgeBase,
  listKnowledgeBases,
  updateKnowledgeBase
} from "@/api/knowledge";
import type { KnowledgeBase } from "@/api/knowledge";
import { labelOf, roleLabels } from "@/utils/pdlDisplay";
import PdlStatus from "@/components/PdlStatus/index.vue";

defineOptions({ name: "KnowledgeList" });
const router = useRouter();
const items = ref<KnowledgeBase[]>([]);
const loading = ref(false);
const error = ref("");
const search = ref("");
const dialog = ref(false);
const saving = ref(false);
const formError = ref("");
const form = reactive({
  id: "",
  name: "",
  description: "",
  refuse_message: "",
  refuse_guide: "",
  role: ""
});

async function load() {
  loading.value = true;
  error.value = "";
  try {
    const result = await listKnowledgeBases({
      page: 1,
      page_size: 100,
      search: search.value
    });
    items.value = result.items;
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "知识库加载失败";
  } finally {
    loading.value = false;
  }
}
function open(item?: KnowledgeBase) {
  form.id = item?.id ?? "";
  form.name = item?.name ?? "";
  form.description = item?.description ?? "";
  form.refuse_message = item?.refuse_message ?? "";
  form.refuse_guide = item?.refuse_guide ?? "";
  form.role = item?.role ?? "";
  formError.value = "";
  dialog.value = true;
}
function clearSearch() {
  search.value = "";
  load();
}
async function save() {
  formError.value = "";
  if (!form.name.trim()) {
    formError.value = "请输入知识库名称";
    return;
  }
  if (saving.value) return;
  saving.value = true;
  try {
    if (form.id)
      await updateKnowledgeBase(form.id, {
        ...(form.role === "editor"
          ? {}
          : { name: form.name, description: form.description }),
        refuse_message: form.refuse_message,
        refuse_guide: form.refuse_guide
      });
    else
      await createKnowledgeBase({
        name: form.name,
        description: form.description
      });
    dialog.value = false;
    ElMessage.success("已保存");
    await load();
  } catch (cause) {
    formError.value =
      cause instanceof Error ? cause.message : "保存失败，请重试";
  } finally {
    saving.value = false;
  }
}
async function remove(item: KnowledgeBase) {
  await ElMessageBox.confirm(
    `确认删除知识库“${item.name}”？文档、索引及访问权限将按流程清理，此操作不可撤销。`,
    "删除确认",
    {
      type: "warning",
      confirmButtonText: "删除",
      cancelButtonText: "取消",
      closeOnClickModal: false
    }
  );
  await deleteKnowledgeBase(item.id);
  await load();
}
onMounted(load);
</script>

<template>
  <div class="pdl-page">
    <div class="mobile-desktop-guide">
      <h1>请在桌面端管理知识库</h1>
      <p>上传、成员和评测配置需要更大屏幕。</p>
      <el-button type="primary" @click="router.push('/chat/workbench')"
        >前往问答</el-button
      >
    </div>
    <el-card class="desktop-only">
      <div class="pdl-page-header pdl-list-header">
        <div>
          <h1>知识库</h1>
          <p class="pdl-page-description">你只能看到有权限的知识库。</p>
        </div>
        <div class="pdl-list-toolbar">
          <el-input
            v-model="search"
            placeholder="搜索知识库"
            clearable
            @clear="load"
            @keyup.enter="load"
          />
          <el-button :loading="loading" @click="load">查询</el-button>
          <el-button type="primary" @click="open()">新建知识库</el-button>
        </div>
      </div>
      <el-alert
        v-if="error"
        type="error"
        :title="error"
        :closable="false"
        class="mb-4"
      >
        <el-button link @click="load">重新加载</el-button>
      </el-alert>
      <el-table v-loading="loading" :data="items">
        <el-table-column prop="name" label="名称" min-width="180">
          <template #default="{ row }">
            <el-button
              link
              type="primary"
              class="pdl-knowledge-name"
              @click="router.push(`/knowledge/detail/${row.id}`)"
            >
              {{ row.name }}
            </el-button>
          </template>
        </el-table-column>
        <el-table-column
          prop="description"
          label="说明"
          min-width="220"
          show-overflow-tooltip
        />
        <el-table-column label="我的角色" width="150">
          <template #default="{ row }">{{
            labelOf(roleLabels, row.role)
          }}</template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <PdlStatus
              :label="row.status === 'active' ? '正常' : row.status"
              :tone="row.status === 'active' ? 'success' : 'neutral'"
            />
          </template>
        </el-table-column>
        <el-table-column
          label="操作"
          width="220"
          fixed="right"
          align="right"
          header-align="right"
        >
          <template #default="{ row }">
            <el-button
              link
              type="primary"
              @click="router.push(`/knowledge/detail/${row.id}`)"
              >进入</el-button
            >
            <el-button
              v-if="['system_admin', 'kb_admin', 'editor'].includes(row.role)"
              link
              @click="open(row)"
              >编辑</el-button
            >
            <el-button
              v-if="['system_admin', 'kb_admin'].includes(row.role)"
              link
              type="danger"
              @click="remove(row)"
              >删除</el-button
            >
          </template>
        </el-table-column>
        <template #empty>
          <div class="pdl-empty-state">
            <p>
              {{ search ? "没有匹配的知识库" : "你还不是任何知识库的成员" }}
            </p>
            <span>
              {{
                search
                  ? "请调整搜索条件，或清除搜索查看全部授权知识库。"
                  : "请联系知识库管理员添加权限。"
              }}
            </span>
            <el-button v-if="search" @click="clearSearch">清除搜索</el-button>
          </div>
        </template>
      </el-table>
    </el-card>
    <el-dialog
      v-model="dialog"
      :title="form.id ? '编辑知识库' : '新建知识库'"
      width="520px"
    >
      <el-alert
        v-if="formError"
        type="error"
        :title="formError"
        :closable="false"
        class="mb-4"
      />
      <el-form label-width="80px" @submit.prevent>
        <el-form-item label="名称" required>
          <el-input
            v-model="form.name"
            maxlength="128"
            :disabled="form.role === 'editor'"
            autofocus
            @input="formError = ''"
            @keyup.enter="save"
          />
        </el-form-item>
        <el-form-item label="说明"
          ><el-input
            v-model="form.description"
            type="textarea"
            :disabled="form.role === 'editor'"
            maxlength="1024"
        /></el-form-item>
        <template v-if="form.id">
          <el-form-item label="拒答文案">
            <el-input
              v-model="form.refuse_message"
              aria-label="拒答文案"
              type="textarea"
              :rows="3"
              maxlength="500"
              show-word-limit
              placeholder="留空使用默认：现有资料不足以回答该问题。"
            />
          </el-form-item>
          <el-form-item label="拒答引导">
            <el-input
              v-model="form.refuse_guide"
              aria-label="拒答引导"
              type="textarea"
              :rows="3"
              maxlength="1000"
              show-word-limit
              placeholder="可选，例如：请联系知识库管理员补充资料。"
            />
            <div class="form-tip">
              纯文本显示；多知识库问答始终使用默认文案。
            </div>
          </el-form-item>
        </template>
      </el-form>
      <template #footer>
        <el-button @click="dialog = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="save"
          >保存</el-button
        >
      </template>
    </el-dialog>
  </div>
</template>

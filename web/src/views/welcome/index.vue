<template>
  <div class="welcome-container">
    <section class="welcome-card" aria-labelledby="welcome-title">
      <div class="welcome-content">
        <p class="welcome-eyebrow">PDL Knowledge</p>
        <h1 id="welcome-title" class="welcome-title">
          欢迎回来，{{ nickname }}
        </h1>
        <p class="welcome-subtitle">
          {{ currentDate }} {{ currentTime }} · 从授权资料中查找答案并核对来源。
        </p>
        <div class="role-tag">
          <span class="role-label">当前角色</span>
          <el-tag effect="plain">
            <el-icon><component :is="useRenderIcon(Role)" /></el-icon>
            {{ roleName }}
          </el-tag>
        </div>
      </div>
    </section>

    <div class="bottom-section">
      <el-card shadow="never" class="quick-links-card">
        <template #header>
          <div class="card-header-title">
            <span>快捷入口</span>
          </div>
        </template>
        <div v-if="quickLinks.length === 0" class="empty-text">
          暂无快捷入口
        </div>
        <div v-else class="quick-links-grid">
          <button
            v-for="link in quickLinks"
            :key="link.path"
            type="button"
            class="quick-link-item"
            @click="handleQuickLink(link.path)"
          >
            <span class="quick-link-icon" aria-hidden="true">
              <component :is="useRenderIcon(link.icon)" />
            </span>
            <span class="quick-link-name">{{ link.name }}</span>
          </button>
        </div>
      </el-card>

      <el-card shadow="never" class="login-info-card">
        <template #header>
          <div class="card-header-title">
            <el-icon><component :is="useRenderIcon(User)" /></el-icon>
            <span>登录信息</span>
          </div>
        </template>
        <div>
          <div class="info-item">
            <el-icon><component :is="useRenderIcon(User)" /></el-icon>
            <span class="info-label">用户名：</span>
            <span class="info-value">{{ loginInfo.username }}</span>
          </div>
          <el-divider />
          <div class="info-item">
            <el-icon><component :is="useRenderIcon(Time)" /></el-icon>
            <span class="info-label">登录时间：</span>
            <span class="info-value">{{ loginInfo.loginTime || "-" }}</span>
          </div>
          <el-divider />
          <div class="info-item">
            <el-icon><component :is="useRenderIcon(Calendar)" /></el-icon>
            <span class="info-label">当前时间：</span>
            <span class="info-value">{{ currentTime }}</span>
          </div>
        </div>
      </el-card>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted } from "vue";
import { useUserStoreHook } from "@/store/modules/user";
import { usePermissionStoreHook } from "@/store/modules/permission";
import { useRouter } from "vue-router";
import { useRenderIcon } from "@/components/ReIcon/src/hooks";
import { getLoginLogList } from "@/api/system";
import { hasPerms } from "@/utils/auth";

import User from "~icons/ri/user-3-line";
import Role from "~icons/ri/shield-user-line";
import Time from "~icons/ri/time-line";
import Calendar from "~icons/ri/calendar-line";

import Home from "~icons/ri/home-4-line";
import UserManage from "~icons/ri/user-settings-line";
import RoleManage from "~icons/ri/admin-line";
import MenuManage from "~icons/ri/menu-line";
import Log from "~icons/ri/file-list-line";
import LoginLog from "~icons/ri/login-circle-line";
import Setting from "~icons/ri/settings-3-line";
import DefaultIcon from "~icons/ri/apps-line";
import Knowledge from "~icons/ri/book-2-line";
import Chat from "~icons/ri/chat-3-line";
import Evaluation from "~icons/ri/bar-chart-box-line";
import Monitor from "~icons/ri/dashboard-3-line";
import Online from "~icons/ri/group-line";

defineOptions({
  name: "Welcome"
});

const router = useRouter();
const userStore = useUserStoreHook();
const permissionStore = usePermissionStoreHook();

const currentTime = ref("");
const currentDate = ref("");

const loginInfo = ref({
  username: "",
  loginTime: "",
  currentTime: ""
});

const nickname = computed(
  () => userStore.nickname || userStore.username || "管理员"
);
const roles = computed(() => userStore.roles || []);

const roleName = computed(() => {
  if (roles.value.includes("admin") || roles.value.includes("超级管理员")) {
    return "超级管理员";
  }
  return roles.value[0] || "普通用户";
});

const iconComponents: Record<string, any> = {
  "ri:home-4-line": Home,
  "ri:user-settings-line": UserManage,
  "ri:admin-line": RoleManage,
  "ri:menu-line": MenuManage,
  "ri:file-list-line": Log,
  "ri:login-circle-line": LoginLog,
  "ri:settings-3-line": Setting,
  "ri:settings-4-line": Setting,
  "ri:book-2-line": Knowledge,
  "ri:chat-3-line": Chat,
  "ri:bar-chart-box-line": Evaluation,
  "ri:dashboard-3-line": Monitor,
  "ri:group-line": Online,
  "ep/collection": Knowledge,
  "ep/chat-dot-round": Chat,
  "ep/home-filled": Home
};

const quickLinks = computed(() => {
  const menus = permissionStore.wholeMenus || [];
  const links: any[] = [];

  const processMenu = (menu: any) => {
    if (menu.children && menu.children.length > 0) {
      menu.children.forEach((child: any) => {
        if (child.path && child.meta?.title && !child.meta?.hidden) {
          if (links.find(l => l.path === child.path)) {
            return;
          }

          const iconName = child.meta?.icon || "";
          let iconComponent = iconComponents[iconName];

          if (!iconComponent) {
            const path = child.path.toLowerCase();
            if (path.includes("knowledge")) iconComponent = Knowledge;
            else if (path.includes("chat")) iconComponent = Chat;
            else if (path.includes("evaluation")) iconComponent = Evaluation;
            else if (path.includes("monitor")) iconComponent = Monitor;
            else if (path.includes("online")) iconComponent = Online;
            else if (path.includes("user")) iconComponent = UserManage;
            else if (path.includes("role")) iconComponent = RoleManage;
            else if (path.includes("menu")) iconComponent = MenuManage;
            else if (path.includes("operation") || path.includes("log"))
              iconComponent = Log;
            else if (path.includes("login")) iconComponent = LoginLog;
            else if (path.includes("setting")) iconComponent = Setting;
            else iconComponent = DefaultIcon;
          }

          links.push({
            name: child.meta.title,
            path: child.path,
            icon: iconComponent
          });
        }
      });
    }
  };

  menus.forEach(processMenu);
  return links.slice(0, 14);
});

const updateTime = () => {
  const now = new Date();
  const days = [
    "星期日",
    "星期一",
    "星期二",
    "星期三",
    "星期四",
    "星期五",
    "星期六"
  ];

  currentDate.value = `${now.getFullYear()}年${now.getMonth() + 1}月${now.getDate()}日 ${days[now.getDay()]}`;
  currentTime.value = now.toLocaleTimeString("zh-CN", {
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit"
  });

  loginInfo.value.currentTime = `${currentDate.value} ${currentTime.value}`;
};

const fetchLoginTime = async () => {
  // 无登录日志查看权限的角色直接跳过（避免后端拒绝并触发统一无权限提示）
  if (!hasPerms("system:log:login:view")) return;
  try {
    const res = await getLoginLogList({ page: 1, pageSize: 1 });
    if (res.code === 200 && res.data.list.length > 0) {
      loginInfo.value.loginTime = res.data.list[0].createdAt;
    }
  } catch (error) {
    if (import.meta.env.DEV) {
      console.error("获取登录时间失败:", error);
    }
  }
};

const handleQuickLink = (path: string) => {
  router.push(path);
};

let timer: ReturnType<typeof setInterval> | null = null;

onMounted(() => {
  loginInfo.value.username = userStore.username || "";
  updateTime();
  timer = setInterval(updateTime, 1000);
  fetchLoginTime();
});

onUnmounted(() => {
  if (timer) clearInterval(timer);
});
</script>

<style scoped lang="scss">
.welcome-card {
  padding: 28px 32px;
  margin-bottom: 20px;
  color: var(--pdl-text);
  background: var(--pdl-bg-surface);
  border: 1px solid var(--pdl-border);
  border-radius: 8px;
}

.welcome-content {
  max-width: 720px;
}

.welcome-eyebrow {
  margin: 0 0 16px;
  font-size: 12px;
  font-weight: 600;
  line-height: 18px;
  color: var(--pdl-text-secondary);
  text-transform: uppercase;
  letter-spacing: 0.08em;
}

.welcome-title {
  margin: 0 0 12px;
  font-size: 28px;
  font-weight: 600;
  line-height: 40px;
}

.welcome-subtitle {
  margin: 0 0 20px;
  font-size: 14px;
  line-height: 24px;
  color: var(--pdl-text-secondary);
}

.role-tag {
  display: flex;
  gap: 8px;
  align-items: center;
}

.role-label {
  font-size: 13px;
  color: var(--pdl-text-secondary);
}

.quick-links-card {
  :deep(.el-card__header) {
    padding: 15px 20px;
    border-bottom: none;
  }

  :deep(.el-card__body) {
    padding: 0;
  }
}

.card-header-title {
  display: flex;
  gap: 8px;
  align-items: center;
  font-size: 16px;
  font-weight: 500;
}

.quick-links-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(100px, 1fr));
  gap: 16px;
  padding: 20px;
}

.quick-link-item {
  display: flex;
  flex-direction: column;
  align-items: center;
  width: 100%;
  padding: 16px 8px;
  font-family: var(--pdl-font-sans);
  color: var(--pdl-text);
  cursor: pointer;
  background: transparent;
  border: 1px solid transparent;
  border-radius: 8px;
  transition:
    background-color 0.18s ease,
    border-color 0.18s ease;

  &:hover {
    background: var(--pdl-bg-page);
    border-color: var(--pdl-border);
  }

  &:focus-visible {
    outline: 2px solid var(--pdl-focus);
    outline-offset: 2px;
  }
}

.quick-link-icon {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 44px;
  height: 44px;
  margin-bottom: 10px;
  font-size: 22px;
  color: var(--pdl-text-secondary);
  background: var(--pdl-bg-subtle);
  border: 1px solid var(--pdl-border);
  border-radius: 8px;
}

.quick-link-name {
  font-size: 14px;
  text-align: center;
}

.login-info-card {
  height: fit-content;

  :deep(.el-card__header) {
    padding: 15px 20px;
    border-bottom: none;
  }

  :deep(.el-card__body) {
    padding: 20px;
  }
}

.info-item {
  display: flex;
  gap: 10px;
  align-items: center;
  padding: 8px 0;

  .el-icon {
    font-size: 16px;
    color: var(--pdl-text-secondary);
  }
}

.info-label {
  min-width: 80px;
  font-size: 14px;
  color: var(--el-text-color-secondary);
}

.info-value {
  font-size: 14px;
  font-weight: 500;
}

:deep(.el-divider) {
  margin: 8px 0;
}

.bottom-section {
  display: grid;
  grid-template-columns: 1fr 320px;
  gap: 20px;
  align-items: start;
}

.empty-text {
  padding: 40px 0;
  color: var(--el-text-color-secondary);
  text-align: center;
}

@media (width <= 768px) {
  .welcome-card {
    padding: 24px;
  }

  .welcome-title {
    font-size: 24px;
    line-height: 36px;
  }

  .bottom-section {
    grid-template-columns: 1fr;
  }

  .quick-links-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
    padding: 16px;
  }
}
</style>

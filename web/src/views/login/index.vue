<template>
  <div ref="loginFormRef" class="select-none">
    <div class="login-container">
      <div class="login-intro">
        <div class="login-brand">
          <img src="/pdl-wordmark-black.svg" alt="PDL" />
          <h2 class="outline-hidden">Knowledge</h2>
        </div>
        <h1>权限清晰，回答有出处。</h1>
        <p>面向企业内部的私有化知识库问答。</p>
      </div>
      <div class="login-box">
        <div class="login-form">
          <div class="login-form-heading">
            <h2>登录</h2>
            <p>使用企业账号访问已授权的知识库。</p>
          </div>
          <el-form
            ref="ruleFormRef"
            :model="ruleForm"
            :rules="loginRules"
            label-position="top"
            size="large"
          >
            <Motion :delay="100">
              <el-form-item
                :rules="[
                  {
                    required: true,
                    message: '请输入账号',
                    trigger: 'blur'
                  }
                ]"
                label="账号"
                prop="username"
              >
                <el-input
                  v-model="ruleForm.username"
                  clearable
                  autocomplete="username"
                  placeholder="请输入账号"
                  :prefix-icon="useRenderIcon(User)"
                />
              </el-form-item>
            </Motion>

            <Motion :delay="150">
              <el-form-item label="密码" prop="password">
                <el-input
                  v-model="ruleForm.password"
                  clearable
                  show-password
                  autocomplete="current-password"
                  placeholder="请输入密码"
                  :prefix-icon="useRenderIcon(Lock)"
                />
              </el-form-item>
            </Motion>

            <Motion :delay="180">
              <el-form-item label="验证码" prop="captchaCode">
                <div class="flex w-full gap-2">
                  <el-input
                    v-model="ruleForm.captchaCode"
                    clearable
                    autocomplete="one-time-code"
                    placeholder="请输入验证码"
                    :prefix-icon="useRenderIcon(Shield)"
                    class="flex-1"
                    @keyup.enter="onLogin(ruleFormRef)"
                  />
                  <button
                    type="button"
                    class="captcha-img cursor-pointer rounded border border-[var(--pdl-border)]"
                    aria-label="刷新验证码"
                    title="点击刷新验证码"
                    @click="refreshCaptcha"
                  >
                    <img
                      v-if="captchaImg"
                      :src="captchaImg"
                      alt="验证码，点击刷新"
                      class="h-[40px] w-[120px] rounded"
                    />
                    <span
                      v-else
                      class="flex h-[40px] w-[120px] items-center justify-center text-sm text-gray-400"
                    >
                      点击刷新
                    </span>
                  </button>
                </div>
              </el-form-item>
            </Motion>

            <Motion :delay="220">
              <div class="mb-4 flex items-center">
                <el-checkbox v-model="rememberMe" label="7天免登录" />
              </div>
            </Motion>

            <Motion :delay="250">
              <el-button
                class="w-full mt-4!"
                size="default"
                type="primary"
                :loading="loading"
                :disabled="disabled"
                @click="onLogin(ruleFormRef)"
              >
                登录
              </el-button>
            </Motion>
          </el-form>
        </div>
      </div>
    </div>
    <div class="login-powered">
      Powered by <img src="/pdl-wordmark-black.svg" alt="PDL" />
    </div>
  </div>
</template>

<script setup lang="ts">
import Motion from "./utils/motion";
import { useRouter } from "vue-router";
import { message } from "@/utils/message";
import { loginRules } from "./utils/rule";
import { ref, reactive, toRaw, onMounted } from "vue";
import { debounce } from "@pureadmin/utils";
import { useRenderIcon } from "@/components/ReIcon/src/hooks";
import { useEventListener } from "@vueuse/core";
import type { FormInstance } from "element-plus";
import { useLayout } from "@/layout/hooks/useLayout";
import { useUserStoreHook } from "@/store/modules/user";
import { initRouter, getTopMenu } from "@/router/utils";
import { useDataThemeChange } from "@/layout/hooks/useDataThemeChange";
import { getCaptcha } from "@/api/system";
import { getErrorMessage } from "@/utils/errorCode";

import Lock from "~icons/ri/lock-fill";
import User from "~icons/ri/user-3-fill";
import Shield from "~icons/ri/shield-keyhole-line";

defineOptions({
  name: "Login"
});

const router = useRouter();
const loading = ref(false);
const disabled = ref(false);
const ruleFormRef = ref<FormInstance>();
const captchaImg = ref("");
const loginFormRef = ref<HTMLDivElement | null>(null);
const rememberMe = ref(useUserStoreHook().isRemembered ?? false);

const { initStorage } = useLayout();
initStorage();

const { overallStyle, dataThemeChange } = useDataThemeChange();
dataThemeChange(overallStyle.value);

const ruleForm = reactive({
  username: "",
  password: "",
  captchaId: "",
  captchaCode: ""
});

// 获取验证码
const fetchCaptcha = async () => {
  try {
    const res = await getCaptcha();
    if (res.code === 200) {
      ruleForm.captchaId = res.data.captchaId;
      captchaImg.value = res.data.captchaImg;
    }
  } catch (error) {
    if (import.meta.env.DEV) {
      console.error("获取验证码失败:", error);
    }
    message("验证码加载失败，请刷新重试", { type: "error" });
  }
};

// 刷新验证码
const refreshCaptcha = () => {
  ruleForm.captchaCode = "";
  fetchCaptcha();
};

const onLogin = async (formEl: FormInstance | undefined) => {
  if (!formEl || loading.value) return;
  await formEl.validate(valid => {
    if (valid) {
      loading.value = true;
      useUserStoreHook().SET_ISREMEMBERED(rememberMe.value);
      useUserStoreHook()
        .loginByUsername({
          username: ruleForm.username,
          password: ruleForm.password,
          captchaId: ruleForm.captchaId,
          captchaCode: ruleForm.captchaCode
        })
        .then(res => {
          if (res.code === 200) {
            return initRouter().then(() => {
              disabled.value = true;
              router
                .push(getTopMenu(true).path)
                .then(() => {
                  message("登录成功", { type: "success" });
                })
                .finally(() => (disabled.value = false));
            });
          } else {
            const msg = res.message || getErrorMessage(res.code);
            message(msg, { type: "error" });
            refreshCaptcha();
          }
        })
        .catch((err: any) => {
          message(err?.message || "网络异常，请稍后重试", { type: "error" });
          refreshCaptcha();
        })
        .finally(() => (loading.value = false));
    }
  });
};

const immediateDebounce = debounce(
  (formRef: FormInstance | undefined) => onLogin(formRef),
  1000,
  true
) as (formRef: FormInstance | undefined) => void;

useEventListener(loginFormRef, "keydown", ({ code }) => {
  if (
    ["Enter", "NumpadEnter"].includes(code) &&
    !disabled.value &&
    !loading.value
  )
    immediateDebounce(ruleFormRef.value);
});

onMounted(() => {
  fetchCaptcha();
});
</script>

<style scoped>
@import url("@/style/login.css");
</style>

<style lang="scss" scoped>
:deep(.el-input-group__append, .el-input-group__prepend) {
  padding: 0;
}

:deep(.el-form-item) {
  margin-bottom: 24px;
}

:deep(.el-form-item__label) {
  height: 20px;
  margin-bottom: 6px;
  font-size: 13px;
  line-height: 20px;
  color: var(--pdl-text);
}

:deep(.el-form-item__error) {
  padding-top: 4px;
  font-size: 12px;
  line-height: 16px;
}

.captcha-img {
  flex: none;
  height: 40px;
  padding: 0;
  overflow: hidden;
  background: var(--pdl-bg-surface);
  transition: opacity 0.2s;

  &:hover {
    opacity: 0.8;
  }

  &:focus-visible {
    outline: 2px solid var(--pdl-focus);
    outline-offset: 2px;
  }

  img {
    display: block;
    width: 118px;
    height: 38px;
  }
}
</style>

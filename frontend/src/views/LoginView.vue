<script setup lang="ts">
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import type { FormInstance, FormRules } from 'element-plus'
import { login } from '@/api/authApi'
import { saveSession } from '@/auth/session'

const route = useRoute()
const router = useRouter()

const formRef = ref<FormInstance>()
const loading = ref(false)
const errorText = ref('')

const form = reactive({
  username: '',
  password: '',
})

const rules: FormRules = {
  username: [{ required: true, message: '请输入账号', trigger: 'blur' }],
  password: [
    { required: true, message: '请输入密码', trigger: 'blur' },
    { min: 4, message: '密码至少 4 位', trigger: 'blur' },
  ],
}

function fillDemo(type: 'admin' | 'grid'): void {
  form.username = type
  form.password = type === 'admin' ? 'DemoOnly-2026' : 'DemoOnly-2026'
  errorText.value = ''
}

async function submit(): Promise<void> {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  loading.value = true
  errorText.value = ''
  try {
    const data = await login(form.username.trim(), form.password)
    saveSession(data.token, data.user)
    ElMessage.success(`欢迎，${data.user.name}`)
    const redirect = String(route.query.redirect || '/dashboard')
    router.replace(redirect.startsWith('/') ? redirect : '/dashboard')
  } catch (error) {
    errorText.value = error instanceof Error ? error.message : '登录失败，请稍后重试'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <!-- 左侧品牌区：贺兰山、黄河、沙丘、水车与岩画 -->
    <section class="login-brand">
      <svg class="brand-scene" viewBox="0 0 800 460" preserveAspectRatio="xMidYMax slice" aria-hidden="true">
        <path
          d="M0 380 C 120 340, 220 404, 340 370 S 560 330, 800 380 L800 460 L0 460 Z"
          fill="rgba(226, 197, 140, 0.08)"
        />
        <path
          d="M0 330 L0 292 L82 244 L142 270 L212 210 L282 256 L352 198 L422 248 L502 212 L572 262 L642 226 L712 272 L800 238 L800 460 L0 460 Z"
          fill="rgba(226, 197, 140, 0.06)"
        />
        <path
          d="M0 360 L0 326 L72 296 L124 318 L194 278 L264 322 L334 286 L404 326 L474 294 L544 330 L614 302 L684 336 L764 312 L800 326 L800 460 L0 460 Z"
          fill="rgba(200, 161, 91, 0.12)"
        />
        <path
          d="M-20 268 C 100 208, 190 318, 320 252 S 540 198, 820 264"
          stroke="rgba(200, 161, 91, 0.55)"
          stroke-width="3"
          fill="none"
        />
        <path
          d="M-20 280 C 100 220, 190 330, 320 264 S 540 210, 820 276"
          stroke="rgba(200, 161, 91, 0.16)"
          stroke-width="10"
          fill="none"
        />
      </svg>

      <!-- 贺兰山岩画太阳图腾 -->
      <svg class="brand-sun" viewBox="0 0 120 120" aria-hidden="true">
        <circle cx="60" cy="60" r="19" fill="none" stroke="rgba(226, 197, 140, 0.42)" stroke-width="2" />
        <circle cx="60" cy="60" r="5" fill="rgba(226, 197, 140, 0.32)" />
        <g stroke="rgba(226, 197, 140, 0.3)" stroke-width="2">
          <line x1="60" y1="22" x2="60" y2="8" />
          <line x1="60" y1="98" x2="60" y2="112" />
          <line x1="22" y1="60" x2="8" y2="60" />
          <line x1="98" y1="60" x2="112" y2="60" />
          <line x1="33" y1="33" x2="23" y2="23" />
          <line x1="87" y1="33" x2="97" y2="23" />
          <line x1="33" y1="87" x2="23" y2="97" />
          <line x1="87" y1="87" x2="97" y2="97" />
        </g>
      </svg>

      <!-- 黄河水车剪影 -->
      <svg class="brand-wheel" viewBox="0 0 180 180" aria-hidden="true">
        <g fill="none" stroke="rgba(200, 161, 91, 0.32)" stroke-width="2">
          <circle cx="90" cy="86" r="48" />
          <circle cx="90" cy="86" r="9" />
          <line x1="90" y1="38" x2="90" y2="134" />
          <line x1="42" y1="86" x2="138" y2="86" />
          <line x1="56" y1="52" x2="124" y2="120" />
          <line x1="124" y1="52" x2="56" y2="120" />
          <path d="M90 38 l-9 -13 M138 86 l13 -9 M90 134 l9 13 M42 86 l-13 9 M56 52 l-13 -3 M124 52 l13 -3 M56 120 l-13 3 M124 120 l13 3" />
          <path d="M62 148 l56 6 M70 158 l40 4" />
        </g>
      </svg>

      <div class="brand-top">
        <div class="brand-seal">护</div>
        <div>
          <h1>黄河护哨</h1>
          <p>宁夏沿黄生态网格员巡护智能体</p>
        </div>
      </div>

      <div class="brand-intro">
        <div class="brand-eyebrow">塞上江南 · 沿黄生态守护</div>
        <h2>守护黄河安澜</h2>
        <p class="brand-lead">
          贺兰山下，黄河岸边；一格一哨，守土有责。以 AI 识别、法规检索与工单流转，
          让每一次巡护都有据可查、有法可依。
        </p>
        <ul class="flow-list">
          <li><span>壹</span>拍照上报，自动识别五类隐患</li>
          <li><span>贰</span>匹配《宁夏黄河保护条例》条款</li>
          <li><span>叁</span>规则分级，生成巡护工单</li>
          <li><span>肆</span>Word 工单与 Excel 台账导出</li>
        </ul>
      </div>

      <div class="brand-footer">
        <span>宁夏 · 平罗 · 沿黄生态网格</span>
        <span>演示系统 · 数据仅存本机</span>
      </div>
    </section>

    <!-- 右侧登录区 -->
    <section class="login-panel">
      <div class="login-card">
        <div class="card-corner top-left"></div>
        <div class="card-corner bottom-right"></div>

        <div class="login-heading">
          <span class="login-eyebrow">黄河护哨 · 网格员工作台</span>
          <h2>登录系统</h2>
          <p class="login-sub">请使用演示账号进入巡护工作台</p>
        </div>

        <el-form ref="formRef" :model="form" :rules="rules" size="large" @submit.prevent>
          <el-form-item prop="username">
            <el-input v-model="form.username" placeholder="账号" autocomplete="username" />
          </el-form-item>
          <el-form-item prop="password">
            <el-input
              v-model="form.password"
              type="password"
              show-password
              placeholder="密码"
              autocomplete="current-password"
              @keyup.enter="submit"
            />
          </el-form-item>
          <el-button type="primary" size="large" class="login-btn" :loading="loading" @click="submit">
            登 录
          </el-button>
        </el-form>

        <p v-if="errorText" class="login-error">{{ errorText }}</p>

        <div class="demo-account">
          <span class="demo-label">演示账号</span>
          <button type="button" @click="fillDemo('admin')">管理员 admin / DemoOnly-2026</button>
          <button type="button" @click="fillDemo('grid')">网格员 grid / DemoOnly-2026</button>
        </div>
      </div>

      <p class="login-footer">识别 → 检索 → 分级 → 工单 → 导出</p>
    </section>
  </div>
</template>

<style scoped>
.login-page {
  display: grid;
  grid-template-columns: 1.12fr 1fr;
  min-height: 100vh;
  background: var(--paper);
}

/* ---------- 左侧品牌区 ---------- */
.login-brand {
  position: relative;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  padding: 48px 58px 32px;
  color: #f4efe4;
  background:
    radial-gradient(circle at 88% 12%, rgba(200, 161, 91, 0.18), transparent 38%),
    linear-gradient(150deg, #12232c 0%, #172a34 52%, #1d3b47 100%);
}

.brand-scene,
.brand-sun,
.brand-wheel {
  position: absolute;
  pointer-events: none;
}

.brand-scene {
  left: 0;
  right: 0;
  bottom: 0;
  width: 100%;
  height: 48%;
}

.brand-sun {
  top: 54px;
  right: 58px;
  width: 104px;
  height: 104px;
}

.brand-wheel {
  right: 44px;
  bottom: 58px;
  width: 150px;
  height: 150px;
  opacity: 0.9;
}

.brand-top {
  position: relative;
  z-index: 2;
  display: flex;
  align-items: center;
  gap: 14px;
}

.brand-seal {
  display: flex;
  align-items: center;
  justify-content: center;
  width: 50px;
  height: 50px;
  flex: none;
  border-radius: 7px;
  background: linear-gradient(145deg, #b8402f, #8f2b21);
  color: #fff6e8;
  font-family: 'KaiTi', 'STKaiti', serif;
  font-size: 27px;
  font-weight: 700;
  box-shadow:
    inset 0 0 0 1px rgba(255, 235, 205, 0.45),
    0 6px 18px rgba(0, 0, 0, 0.28);
}

.brand-top h1 {
  margin: 0;
  font-family: 'KaiTi', 'STKaiti', 'Songti SC', serif;
  font-size: 28px;
  letter-spacing: 4px;
  color: #f8f2e4;
}

.brand-top p {
  margin: 4px 0 0;
  font-size: 11px;
  letter-spacing: 1.5px;
  color: rgba(226, 197, 140, 0.72);
}

.brand-intro {
  position: relative;
  z-index: 2;
  max-width: 500px;
  margin: auto 0;
}

.brand-eyebrow {
  display: inline-block;
  padding: 4px 10px;
  border: 1px solid rgba(200, 161, 91, 0.38);
  border-radius: 3px;
  color: var(--gold-300);
  font-size: 11px;
  letter-spacing: 3px;
}

.brand-intro h2 {
  margin: 18px 0 14px;
  font-family: 'Songti SC', 'SimSun', serif;
  font-size: 40px;
  font-weight: 700;
  letter-spacing: 6px;
  line-height: 1.3;
  color: #f9f4e8;
  text-shadow: 0 2px 16px rgba(0, 0, 0, 0.2);
}

.brand-lead {
  margin: 0 0 28px;
  max-width: 430px;
  font-size: 13px;
  line-height: 2;
  letter-spacing: 0.5px;
  color: rgba(244, 239, 228, 0.72);
}

.flow-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 13px;
}

.flow-list li {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 13px;
  letter-spacing: 0.5px;
  color: rgba(244, 239, 228, 0.86);
}

.flow-list span {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  flex: none;
  border: 1px solid rgba(200, 161, 91, 0.45);
  border-radius: 50%;
  font-family: 'KaiTi', 'STKaiti', serif;
  font-size: 13px;
  color: var(--gold-300);
  background: rgba(200, 161, 91, 0.08);
}

.brand-footer {
  position: relative;
  z-index: 2;
  display: flex;
  justify-content: space-between;
  gap: 12px;
  padding-top: 18px;
  border-top: 1px solid rgba(200, 161, 91, 0.16);
  font-size: 11px;
  letter-spacing: 1px;
  color: rgba(226, 197, 140, 0.5);
}

/* ---------- 右侧登录区 ---------- */
.login-panel {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  padding: 44px 24px;
  background:
    radial-gradient(circle at 18% 8%, rgba(200, 161, 91, 0.1), transparent 38%),
    radial-gradient(circle at 90% 92%, rgba(35, 69, 86, 0.06), transparent 42%),
    var(--paper);
}

.login-card {
  position: relative;
  width: min(392px, 100%);
  padding: 38px 34px 30px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: #fffdf9;
  box-shadow: 0 22px 56px rgba(74, 66, 56, 0.1);
}

.card-corner {
  position: absolute;
  width: 28px;
  height: 28px;
  border-color: rgba(200, 161, 91, 0.55);
  border-style: solid;
}

.card-corner.top-left {
  top: 10px;
  left: 10px;
  border-width: 1px 0 0 1px;
}

.card-corner.bottom-right {
  right: 10px;
  bottom: 10px;
  border-width: 0 1px 1px 0;
}

.login-heading {
  margin-bottom: 24px;
}

.login-eyebrow {
  font-size: 11px;
  letter-spacing: 2px;
  color: var(--gold-700);
}

.login-heading h2 {
  margin: 8px 0 6px;
  font-family: 'Songti SC', 'SimSun', serif;
  font-size: 26px;
  font-weight: 700;
  letter-spacing: 3px;
  color: var(--river-900);
}

.login-sub {
  margin: 0;
  font-size: 12px;
  color: var(--ink-400);
}

.login-btn {
  width: 100%;
  margin-top: 6px;
  letter-spacing: 6px;
  background: linear-gradient(90deg, #234556, #1b3a48);
  border: none;
  box-shadow: 0 8px 18px rgba(35, 69, 86, 0.24);
}

.login-btn:hover {
  background: linear-gradient(90deg, #2d5568, #204452);
}

.login-error {
  margin: 14px 0 0;
  padding: 8px 10px;
  border-radius: 6px;
  background: #fbebe7;
  color: var(--seal-red);
  font-size: 12px;
}

.demo-account {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 22px;
  padding-top: 16px;
  border-top: 1px dashed var(--line);
}

.demo-label {
  font-size: 11px;
  color: var(--ink-400);
}

.demo-account button {
  padding: 7px 10px;
  border: 1px solid rgba(200, 161, 91, 0.35);
  border-radius: 6px;
  background: #fdf9f0;
  color: var(--gold-700);
  font-size: 12px;
  font-family: inherit;
  text-align: left;
  cursor: pointer;
  transition: background 0.18s ease;
}

.demo-account button:hover {
  background: var(--gold-100);
}

.login-footer {
  margin-top: 22px;
  font-size: 11px;
  letter-spacing: 1px;
  color: var(--ink-400);
}

@media (max-width: 960px) {
  .login-page {
    grid-template-columns: 1fr;
  }

  .login-brand {
    padding: 28px 24px 26px;
  }

  .brand-intro {
    margin: 30px 0 0;
  }

  .brand-intro h2 {
    font-size: 28px;
    letter-spacing: 4px;
  }

  .brand-lead,
  .flow-list,
  .brand-wheel {
    display: none;
  }

  .brand-sun {
    width: 76px;
    height: 76px;
    top: 26px;
    right: 24px;
  }

  .brand-footer {
    margin-top: 24px;
  }

  .login-panel {
    padding: 26px 16px 40px;
  }
}
</style>
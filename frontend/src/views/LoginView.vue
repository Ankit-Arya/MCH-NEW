<template>
  <main class="login-page">
    <div class="login-bg" aria-hidden="true"></div>
    <section class="login-shell" aria-label="Login panel">
      <div class="info-card">
        <img src="../assets/dmrc-logo.svg" alt="DMRC" class="login-logo" />
        <h1>Comprehensive Housekeeping Inspection Platform</h1>
        <p class="info-copy">Advanced analytics, monitoring and automated KPI workflows.</p>
      </div>

      <form class="login-card" @submit.prevent="submit">
        <div>
          <h2>{{ mode === 'login' ? 'Sign in' : 'Change password' }}</h2>
          <p v-if="mode === 'change'" class="muted">
            Enter your username, current password and a new password. No email or reset link is required.
          </p>
        </div>
        <label>
          <span class="label">Username</span>
          <input class="input" v-model.trim="username" autocomplete="username" required maxlength="80" placeholder="Enter username" />
        </label>
        <template v-if="mode === 'login'">
          <label><span class="label">Password</span><input class="input" type="password" v-model="password" autocomplete="current-password" required placeholder="Enter password" /></label>
        </template>
        <template v-else>
          <label><span class="label">Current password</span><input class="input" type="password" v-model="currentPassword" autocomplete="current-password" required placeholder="Enter current password" /></label>
          <label><span class="label">New password</span><input class="input" type="password" v-model="newPassword" autocomplete="new-password" required minlength="10" maxlength="128" placeholder="At least 10 characters" /></label>
          <label><span class="label">Confirm new password</span><input class="input" type="password" v-model="confirmPassword" autocomplete="new-password" required minlength="10" maxlength="128" placeholder="Repeat new password" /></label>
          <p class="muted password-hint">Use at least 10 characters with a mix of letters, numbers or symbols.</p>
        </template>

        <div class="captcha-block">
          <div class="captcha-row">
            <img v-if="captcha.image" class="captcha-image" :src="captcha.image" alt="Security verification code" />
            <span v-else class="muted">Loading security image…</span>
            <button type="button" class="btn btn-outline captcha-refresh" @click="loadCaptcha" :disabled="captchaLoading" aria-label="Refresh CAPTCHA">↻ New image</button>
          </div>
          <label><span class="label">Enter the 5 characters shown above</span><input class="input" v-model.trim="captchaAnswer" autocomplete="off" maxlength="5" required placeholder="Security code" /></label>
        </div>
        <button class="btn btn-primary login-btn" :disabled="busy || !captcha.captcha_id">
          {{ busy ? 'Please wait…' : mode === 'login' ? 'Login' : 'Change password' }}
        </button>
        <button v-if="mode === 'login'" type="button" class="text-link" @click="setMode('change')">Change password</button>
        <button v-else type="button" class="text-link" @click="goLogin">Back to sign in</button>
        <a v-if="mode === 'login'" class="apk-download-link" href="/downloads/mch_Ver002.apk" download="mch_Ver002.apk">
          Download Android App (APK)
        </a>
        <p v-if="mode === 'login'" class="apk-download-note">For authorized Android devices. Install only the APK provided through this official MCH website.</p>
        <p v-if="mode === 'change'" class="muted password-hint">Forgot your current password? Contact your MCH administrator to reset it.</p>
        <p v-if="error" class="error-box" role="alert">{{ error }}</p>
        <p v-if="notice" class="success-box" role="status">{{ notice }}</p>
        <div class="demo-box">
          <strong>For assistance and queries contact:</strong>
          <span>Sh. Ankit Arya / IT Cell Ops - 8800460307 || Ext. - 113755</span>
        </div>
      </form>
    </section>
  </main>
</template>

<script setup>
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { api } from '../services/api'

const router = useRouter()
const auth = useAuthStore()
const mode = ref('login')
const username = ref('')
const password = ref('')
const currentPassword = ref('')
const newPassword = ref('')
const confirmPassword = ref('')
const captcha = ref({ image: '', captcha_id: '' })
const captchaAnswer = ref('')
const captchaLoading = ref(false)
const busy = ref(false)
const error = ref('')
const notice = ref('')

async function loadCaptcha() {
  captchaLoading.value = true
  captcha.value = { image: '', captcha_id: '' }
  captchaAnswer.value = ''
  try {
    const { data } = await api.get('/auth/captcha', { skipAuthRefresh: true })
    captcha.value = data
  } catch { error.value = 'Unable to load security image. Try refreshing the page.' }
  finally { captchaLoading.value = false }
}
function setMode(value) {
  mode.value = value
  password.value = ''
  currentPassword.value = ''
  newPassword.value = ''
  confirmPassword.value = ''
  error.value = ''
  notice.value = ''
  loadCaptcha()
}
function goLogin() { setMode('login') }

async function submit() {
  busy.value = true
  error.value = ''
  notice.value = ''
  try {
    if (mode.value === 'login') {
      await auth.login(username.value, password.value, captcha.value.captcha_id, captchaAnswer.value)
      const admin = ['SUPER_ADMIN', 'HK_CELL_ADMIN'].includes(auth.user?.role)
      await router.replace(admin ? '/admin/monitor' : '/')
    } else {
      if (newPassword.value !== confirmPassword.value) { error.value = 'New passwords do not match.'; return }
      if (newPassword.value === currentPassword.value) { error.value = 'New password must differ from current password.'; return }
      const { data } = await api.post('/auth/change-password', {
        username: username.value,
        current_password: currentPassword.value,
        new_password: newPassword.value,
        captcha_id: captcha.value.captcha_id,
        captcha_answer: captchaAnswer.value,
      }, { skipAuthRefresh: true })
      auth.logout()
      mode.value = 'login'
      password.value = ''
      currentPassword.value = ''
      newPassword.value = ''
      confirmPassword.value = ''
      notice.value = data.message
    }
  } catch (e) {
    const detail = e?.response?.data?.detail
    error.value = typeof detail === 'string' ? detail : 'Request failed. Please try again.'
  } finally {
    busy.value = false
    if (mode.value !== 'login' || !auth.isLoggedIn) await loadCaptcha()
  }
}
onMounted(loadCaptcha)
</script>

<style scoped>
.login-page { position:relative; min-height:100vh; width:100%; display:grid; place-items:center; padding:clamp(16px,4vw,40px); overflow-x:hidden; overflow-y:auto; background:#071b46; }
.login-bg { position:fixed; inset:0; z-index:0; background:radial-gradient(circle at 15% 10%,rgba(215,25,32,.36),transparent 30%),radial-gradient(circle at 85% 10%,rgba(120,194,225,.32),transparent 32%),linear-gradient(135deg,rgba(6,26,68,.94),rgba(9,43,111,.78)),linear-gradient(135deg,#eaf1ff,#fff); }
.login-bg::after { content:''; position:absolute; inset:0; background:linear-gradient(120deg,rgba(255,255,255,.08),transparent 35%),repeating-linear-gradient(135deg,rgba(255,255,255,.06) 0 1px,transparent 1px 18px); opacity:.58; }
.login-shell { position:relative; z-index:1; width:min(920px,100%); display:grid; grid-template-columns:minmax(0,.95fr) minmax(360px,.8fr); border-radius:28px; overflow:hidden; box-shadow:0 24px 70px rgba(2,8,23,.30); border:1px solid rgba(255,255,255,.25); background:rgba(255,255,255,.72); backdrop-filter:blur(10px); }
.info-card { min-width:0; padding:clamp(28px,5vw,46px); display:flex; flex-direction:column; justify-content:center; color:#0f172a; background:radial-gradient(circle at 0 0,rgba(215,25,32,.16),transparent 34%),linear-gradient(145deg,rgba(212,239,249,.94),rgba(239,247,255,.88)); }
.login-logo { width:min(160px,52vw); height:auto; display:block; margin-bottom:24px; border-radius:18px; box-shadow:0 12px 28px rgba(15,23,42,.13); background:white; }
.info-card h1 { margin-bottom:16px; font-size:clamp(28px,4vw,42px); line-height:1.06; letter-spacing:-.045em; }
.info-copy { max-width:430px; color:#334155; line-height:1.7; font-size:16px; margin-bottom:0; }
.login-card { min-width:0; padding:clamp(28px,5vw,44px); display:flex; flex-direction:column; justify-content:center; gap:16px; background:rgba(255,255,255,.86); color:#111827; }
.login-card h2 { margin-bottom:6px; font-size:clamp(26px,3vw,34px); letter-spacing:-.04em; }
.login-btn { width:100%; }
.apk-download-link { display:flex; justify-content:center; align-items:center; text-align:center; padding:12px 16px; border:1px solid #93c5fd; border-radius:12px; background:#eff6ff; color:#1e40af; font-weight:800; text-decoration:none; transition:background .15s ease; }
.apk-download-link:hover, .apk-download-link:focus-visible { background:#dbeafe; }
.apk-download-note { margin:-6px 0 0; font-size:12px; color:#475569; line-height:1.5; text-align:center; }
.error-box, .success-box { margin:0; padding:12px; border-radius:12px; font-size:13px; font-weight:700; }
.error-box { background:#fee2e2; color:#991b1b; }
.success-box { background:#def7ec; color:#065f46; }
.demo-box { margin-top:2px; background:#f3f6fb; border:1px solid #dbe3f0; border-radius:16px; padding:13px; font-size:12px; line-height:1.65; color:#4b5563; }
.demo-box strong { display:block; margin-bottom:4px; color:#111827; }
.captcha-block { display:grid; gap:10px; padding:12px; border:1px solid #dbe3f0; border-radius:14px; background:#f8fafc; }
.captcha-row { display:flex; gap:10px; align-items:center; flex-wrap:wrap; }
.captcha-image { width:210px; max-width:100%; height:76px; object-fit:contain; border:1px solid #cad5e5; border-radius:8px; }
.captcha-refresh { white-space:nowrap; }
.password-hint { font-size:12px; line-height:1.5; margin:0; }
.text-link { background:none; border:0; color:#0b4a98; cursor:pointer; padding:2px; text-decoration:underline; font-weight:600; }
@media (max-width:860px) { .login-page { align-items:start; padding:16px; } .login-shell { grid-template-columns:1fr; width:min(540px,100%); border-radius:24px; } .info-card { text-align:center; align-items:center; padding:24px 22px 20px; } .login-logo { width:min(130px,42vw); margin-bottom:16px; } .info-copy { max-width:100%; } .login-card { padding:24px 22px 26px; } }
@media (max-width:480px) { .login-page { padding:12px; } .login-shell { border-radius:20px; } .info-card { padding:20px 16px 16px; } .login-card { padding:20px 16px 22px; } .info-card h1 { font-size:24px; } .info-copy { font-size:14px; line-height:1.55; } .login-logo { width:112px; } .demo-box { font-size:11px; } }
</style>

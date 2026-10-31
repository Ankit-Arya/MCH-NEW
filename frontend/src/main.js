import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import { useAuthStore } from './stores/auth'
import { api } from './services/api'
import './assets/styles.css'

const pinia = createPinia()
const app = createApp(App)
app.use(pinia).use(router).mount('#app')

// Lightweight heartbeat for all authenticated users. The admin panel can show
// what route a user is currently viewing. No per-click tracking or page data.
let lastHeartbeat = 0
async function sendPresence() {
  const auth = useAuthStore(pinia)
  if (!auth.user || document.hidden) return
  lastHeartbeat = Date.now()
  try { await api.post('/admin-monitor/presence', { route: router.currentRoute.value.path }) }
  catch { /* heartbeat must not interrupt application workflows */ }
}
router.afterEach(() => { sendPresence() })
window.addEventListener('focus', sendPresence)
document.addEventListener('visibilitychange', () => { if (!document.hidden) sendPresence() })
window.setInterval(() => {
  if (Date.now() - lastHeartbeat > 20000) sendPresence()
}, 25000)

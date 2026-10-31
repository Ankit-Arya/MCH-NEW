<template>
  <RouterView />
  <RouterLink
    v-if="showMonitorShortcut"
    to="/admin/monitor"
    class="admin-monitor-shortcut"
    aria-label="Open admin live activity monitor"
  >
    <span class="monitor-dot" aria-hidden="true"></span> Admin monitor
  </RouterLink>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useAuthStore } from './stores/auth'

const auth = useAuthStore()
const route = useRoute()
const showMonitorShortcut = computed(() =>
  ['SUPER_ADMIN', 'HK_CELL_ADMIN'].includes(auth.user?.role) &&
  route.path !== '/admin/monitor' && route.path !== '/login'
)
</script>

<style scoped>
.admin-monitor-shortcut {
  position: fixed;
  right: max(18px, env(safe-area-inset-right));
  bottom: max(18px, env(safe-area-inset-bottom));
  z-index: 35;
  display: inline-flex;
  gap: 9px;
  align-items: center;
  background: #0b3475;
  color: #fff;
  text-decoration: none;
  border: 1px solid rgba(255,255,255,.24);
  border-radius: 999px;
  padding: 10px 15px;
  box-shadow: 0 5px 20px rgba(6, 26, 68, .24);
  font-size: 13px;
  font-weight: 750;
}
.admin-monitor-shortcut:hover { background: #102c5a; }
.monitor-dot { width: 8px; height: 8px; border-radius: 50%; background: #4ade80; }
@media (max-width: 520px) {
  .admin-monitor-shortcut { font-size: 12px; padding: 9px 12px; }
}
</style>

<template>
  <AppLayout>
    <section class="card monitor-hero">
      <div class="monitor-head">
        <div>
          <p class="monitor-eyebrow">Administration / Security</p>
          <h1>Live activity monitor</h1>
          <p class="muted">Users, application actions and committed database changes in one place. Refreshes every 3 seconds.</p>
        </div>
        <div class="monitor-actions">
          <span class="live-label"><i class="live-dot"></i>{{ paused ? 'Paused' : 'Live · 3s' }}</span>
          <button class="btn btn-outline" type="button" @click="paused = !paused">{{ paused ? 'Resume' : 'Pause' }}</button>
          <button class="btn btn-primary" type="button" :disabled="loading" @click="load">Refresh</button>
          <RouterLink class="btn btn-outline" to="/">Dashboard</RouterLink>
        </div>
      </div>
      <div class="monitor-stats">
        <article><span>Online users</span><strong>{{ snapshot.online_count ?? '—' }}</strong><small>Active during last 90 seconds</small></article>
        <article><span>Recent actions</span><strong>{{ snapshot.activities?.length ?? '—' }}</strong><small>Most recent audited operations</small></article>
        <article><span>DB changes</span><strong>{{ snapshot.db_changes?.length ?? '—' }}</strong><small>Committed row changes (latest 100)</small></article>
        <article><span>Last sync</span><strong class="sync-time">{{ snapshot.server_time ? formatTime(snapshot.server_time) : '—' }}</strong><small>Server timestamp · UTC</small></article>
      </div>
    </section>

    <p v-if="error" role="alert" class="monitor-error">{{ error }}</p>
    <section class="card monitor-table-panel">
      <div class="monitor-toolbar">
        <div class="monitor-tabs" role="tablist" aria-label="Monitoring feed">
          <button type="button" :class="{active:tab==='activity'}" @click="tab='activity'">User activity</button>
          <button type="button" :class="{active:tab==='db'}" @click="tab='db'">Database changes</button>
          <button type="button" :class="{active:tab==='online'}" @click="tab='online'">Who's online</button>
        </div>
        <label class="monitor-search"><span class="sr-only">Filter results</span><input class="input" v-model.trim="filter" placeholder="Filter by user, table, action…" /></label>
      </div>
      <p v-if="!filtered.length" class="muted empty-feed">{{ loading ? 'Loading activity…' : 'No matching records in the current window.' }}</p>
      <div v-else class="monitor-scroll">
        <table class="table monitor-table">
          <thead v-if="tab === 'activity'"><tr><th>When (UTC)</th><th>Who</th><th>Action</th><th>Entity</th></tr></thead>
          <thead v-else-if="tab === 'db'"><tr><th>When (UTC)</th><th>Who</th><th>Change</th><th>Record</th><th>Fields affected</th></tr></thead>
          <thead v-else><tr><th>Last seen (UTC)</th><th>User</th><th>Role</th><th>Current page</th></tr></thead>
          <tbody v-if="tab==='activity'">
            <tr v-for="row in filtered" :key="row.id">
              <td class="mono">{{ formatTime(row.created_at) }}</td>
              <td><strong>{{ row.actor.name }}</strong><small>{{ row.actor.username }}</small></td>
              <td><span class="event-tag">{{ row.action }}</span></td>
              <td>{{ row.entity_type || '—' }}<span v-if="row.entity_id" class="mono"> #{{ row.entity_id }}</span><span v-if="row.page" class="mono"> {{ row.page }}</span></td>
            </tr>
          </tbody>
          <tbody v-else-if="tab==='db'">
            <tr v-for="row in filtered" :key="row.id">
              <td class="mono">{{ formatTime(row.created_at) }}</td>
              <td><strong>{{ row.actor.name }}</strong><small>{{ row.actor.username }}</small></td>
              <td><span class="event-tag" :class="row.operation.toLowerCase()">{{ row.operation }}</span> <strong>{{ row.table }}</strong></td>
              <td class="mono">{{ row.record_key || '—' }}</td>
              <td class="field-list">{{ row.changed_fields.join(', ') || 'Row removed' }}</td>
            </tr>
          </tbody>
          <tbody v-else>
            <tr v-for="row in filtered" :key="row.user_id">
              <td class="mono">{{ formatTime(row.last_seen_at) }}</td>
              <td><strong>{{ row.name }}</strong><small>{{ row.username }}</small></td>
              <td>{{ row.role }}</td>
              <td class="mono">{{ row.route }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="monitor-footnote">Database changes are recorded by PostgreSQL triggers, including writes made outside the web app. A direct database client is shown as System / DB client. Changes display table, record key, and affected field names only—not confidential row values. Records are shown after commit.</p>
    </section>
  </AppLayout>
</template>

<script setup>
import { computed, onMounted, onBeforeUnmount, ref } from 'vue'
import AppLayout from '../components/AppLayout.vue'
import { api } from '../services/api'

const tab = ref('activity')
const filter = ref('')
const paused = ref(false)
const loading = ref(false)
const error = ref('')
const snapshot = ref({ online_count: null, online_users: [], activities: [], db_changes: [] })
let pollTimer = null
let inFlight = false

function formatTime(ts) {
  return ts ? new Date(ts).toLocaleString('en-GB', { timeZone: 'UTC', hour12: false }) : '—'
}
async function load() {
  if (inFlight) return
  inFlight = true
  loading.value = true
  try {
    const { data } = await api.get('/admin-monitor/snapshot', { params: { limit: 100 } })
    snapshot.value = data
    error.value = ''
  } catch (e) { error.value = e?.response?.data?.detail || 'Monitoring feed unavailable.' }
  finally { loading.value = false; inFlight = false }
}
const filtered = computed(() => {
  const source = tab.value === 'online' ? snapshot.value.online_users : tab.value === 'db' ? snapshot.value.db_changes : snapshot.value.activities
  const q = filter.value.toLowerCase()
  return (source || []).filter(item => JSON.stringify(item).toLowerCase().includes(q))
})
onMounted(() => {
  load()
  pollTimer = window.setInterval(() => { if (!paused.value && !document.hidden) load() }, 3000)
})
onBeforeUnmount(() => window.clearInterval(pollTimer))
</script>

<style scoped>
.monitor-hero { padding:clamp(18px,3vw,30px); }
.monitor-head { display:flex; align-items:start; justify-content:space-between; gap:18px; flex-wrap:wrap; }
.monitor-eyebrow { margin:0 0 6px; font-size:12px; font-weight:750; text-transform:uppercase; letter-spacing:.08em; color:#64748b; }
.monitor-head h1 { margin:0 0 6px; font-size:clamp(25px,3vw,34px); }
.monitor-head p { margin-top:0; }
.monitor-actions { display:flex; align-items:center; flex-wrap:wrap; gap:9px; }
.live-label { display:inline-flex; align-items:center; gap:8px; color:#176747; font-size:13px; font-weight:800; padding:9px 10px; background:#ecfdf5; border-radius:30px; }
.live-dot { display:block; width:8px; height:8px; border-radius:50%; background:#16a34a; box-shadow:0 0 0 4px rgba(22,163,74,.13); }
.monitor-stats { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:12px; margin-top:24px; }
.monitor-stats article { padding:15px; border:1px solid #e2e8f0; border-radius:14px; background:#f8fafc; display:flex; gap:5px; flex-direction:column; }
.monitor-stats span { font-weight:700; font-size:12px; color:#475569; }
.monitor-stats strong { font-size:26px; color:#0f172a; font-variant-numeric:tabular-nums; }
.monitor-stats small { font-size:11px; color:#64748b; }
.monitor-stats .sync-time { font-size:15px; padding-top:8px; }
.monitor-table-panel { margin-top:16px; padding:clamp(14px,2vw,24px); }
.monitor-toolbar { display:flex; align-items:center; justify-content:space-between; gap:14px; flex-wrap:wrap; margin-bottom:20px; }
.monitor-tabs { display:flex; gap:5px; padding:4px; background:#f1f5f9; border-radius:11px; flex-wrap:wrap; }
.monitor-tabs button { border:0; padding:9px 14px; cursor:pointer; background:none; font-weight:700; border-radius:9px; color:#475569; }
.monitor-tabs button.active { background:#fff; color:#0b4089; box-shadow:0 1px 4px #d0dae8; }
.monitor-search { min-width:220px; flex:1; max-width:330px; }
.monitor-scroll { overflow:auto; max-height:min(60vh,700px); }
.monitor-table { width:100%; border-collapse:collapse; white-space:nowrap; font-size:13px; }
.monitor-table th { position:sticky; top:0; background:#f5f8fc; color:#475569; text-align:left; z-index:1; }
.monitor-table td,.monitor-table th { padding:12px 11px; border-bottom:1px solid #e8edf4; vertical-align:top; }
.monitor-table td small { display:block; color:#64748b; margin-top:4px; }
.mono { font-family:ui-monospace,SFMono-Regular,Consolas,monospace; font-size:12px; }
.event-tag { display:inline-block; border-radius:7px; padding:4px 7px; background:#eaf1fb; color:#194d88; font-size:11px; font-weight:800; }
.event-tag.delete { background:#fce7e7; color:#991b1b; }
.event-tag.insert { background:#dcfce7; color:#166534; }
.event-tag.update { background:#fef3c7; color:#92400e; }
.field-list { max-width:430px; white-space:normal; overflow-wrap:anywhere; color:#475569; }
.empty-feed { padding:30px 8px; }
.monitor-footnote { font-size:12px; color:#64748b; margin:18px 0 0; line-height:1.7; }
.monitor-error { padding:12px; background:#fef2f2; color:#991b1b; border-radius:9px; }
.sr-only { position:absolute; width:1px; height:1px; overflow:hidden; clip:rect(0,0,0,0); }
@media (max-width:800px) { .monitor-stats { grid-template-columns:repeat(2,minmax(0,1fr)); } .monitor-search { max-width:none; } }
@media (max-width:480px) { .monitor-stats { grid-template-columns:1fr 1fr; } .monitor-stats strong { font-size:21px; } }
</style>

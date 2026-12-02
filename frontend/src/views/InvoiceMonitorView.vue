<template>
  <AppLayout>
    <section class="card">
      <h1>Invoice & Penalty Monitoring</h1>
      <p class="muted">Amounts use the GM-finalized KPI penalty rules. Billing processing is on the 5th after each reporting period.</p>
      <p v-if="error" class="error-card">{{ error }}</p>
      <p v-if="notice" class="success-text">{{ notice }}</p>
    </section>
    <section v-if="canManage" class="card section-gap">
      <h2>Enter invoice</h2>
      <form @submit.prevent="createInvoice" class="toolbar-grid">
        <label>Contract <select class="input" v-model.number="draft.contract_id" required><option disabled value="">Choose contract</option><option v-for="c in activeContracts" :value="c.id" :key="c.id">{{ c.contract_code }} — {{ c.contract_name }}</option></select></label>
        <label>Billing cycle <select class="input" v-model.number="draft.billing_cycle_id" required><option disabled value="">Choose cycle</option><option v-for="c in cycles" :value="c.id" :key="c.id">{{ c.name }} ({{ c.start_date }} to {{ c.end_date }})</option></select></label>
        <label>Invoice number <input class="input" v-model.trim="draft.invoice_number" maxlength="120" required /></label>
        <label>Invoice date <input class="input" v-model="draft.invoice_date" type="date" required /></label>
        <label>Invoice amount (INR) <input class="input" v-model.number="draft.invoice_amount" type="number" min="0.01" step="0.01" required /></label>
        <label>Remarks <input class="input" v-model.trim="draft.notes" maxlength="2000" /></label>
        <div><button class="btn btn-primary" :disabled="saving">{{ saving ? 'Calculating...' : 'Calculate penalty & save invoice' }}</button></div>
      </form>
      <p class="muted">An invoice is created as a draft. Penalties are calculated from final GM/Ops-approved inspections and cannot be manually overridden here.</p>
    </section>
    <section class="card section-gap">
      <div class="hero-row"><h2>Invoices</h2><button class="btn btn-muted" @click="load" :disabled="loading">Refresh</button></div>
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th>Invoice</th><th>Billing / Processing</th><th>Contract</th><th>Invoice amount</th><th>Penalty</th><th>Payable</th><th>Status</th><th>Action</th></tr></thead>
          <tbody>
            <tr v-for="row in invoices" :key="row.id">
              <td><strong>{{ row.invoice_number }}</strong><br/><small>{{ row.invoice_date }}</small></td>
              <td>{{ cycleName(row.billing_cycle_id) }}<br/><small>5th: {{ row.billing_processing_date }}</small></td>
              <td>{{ contractName(row.contract_id) }}</td>
              <td>{{ money(row.invoice_amount) }}</td><td>{{ money(row.penalty_amount) }}</td>
              <td><strong>{{ money(row.payable_amount) }}</strong></td>
              <td>{{ row.status }}</td>
              <td v-if="canManage">
                <button v-if="row.status === 'DRAFT' || row.status === 'RETURNED'" class="btn btn-muted" @click="advance(row, 'SUBMITTED')">Submit</button>
                <template v-else-if="row.status === 'SUBMITTED'"><button class="btn btn-primary" @click="advance(row, 'PROCESSED')">Process</button> <button class="btn btn-muted" @click="advance(row, 'RETURNED')">Return</button></template>
              </td><td v-else>—</td>
            </tr>
            <tr v-if="!invoices.length"><td colspan="8" class="muted">No invoices in your permitted scope.</td></tr>
          </tbody>
        </table>
      </div>
    </section>
  </AppLayout>
</template>
<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import AppLayout from '../components/AppLayout.vue'
import { api } from '../services/api'
import { useAuthStore } from '../stores/auth'
const auth = useAuthStore()
const canManage = computed(() => ['SUPER_ADMIN', 'HK_CELL_ADMIN'].includes(auth.user?.role))
const invoices = ref([]), contracts = ref([]), cycles = ref([])
const error = ref(''), notice = ref(''), loading = ref(false), saving = ref(false)
const draft = reactive({ invoice_number: '', invoice_date: new Date().toISOString().slice(0,10), contract_id: '', billing_cycle_id: '', invoice_amount: '', notes: '' })
const activeContracts = computed(() => contracts.value.filter(c => c.is_active !== false))
const money = n => new Intl.NumberFormat('en-IN', {style:'currency',currency:'INR'}).format(Number(n || 0))
const contractName = id => contracts.value.find(c=>c.id===id)?.contract_code || `Contract ${id}`
const cycleName = id => cycles.value.find(c=>c.id===id)?.name || `Cycle ${id}`
const failure = e => e?.response?.data?.detail || e?.message || 'Request failed'
async function load() {
  loading.value = true; error.value = ''
  try {
    const [master, list] = await Promise.all([api.get('/master/bootstrap'), api.get('/invoices')])
    contracts.value = master.data.contracts || []
    cycles.value = master.data.billing_cycles || []
    invoices.value = list.data || []
  } catch(e) { error.value = failure(e) }
  finally { loading.value = false }
}
async function createInvoice() {
  saving.value = true; error.value = ''; notice.value = ''
  try {
    const resp = await api.post('/invoices', {...draft})
    notice.value = `Invoice ${resp.data.invoice_number} saved with calculated penalty ${money(resp.data.penalty_amount)}.`
    await load()
  } catch (e) { error.value = failure(e) }
  finally { saving.value = false }
}
async function advance(row, status) {
  if (!window.confirm(`Change ${row.invoice_number} from ${row.status} to ${status}?`)) return
  error.value = ''; notice.value = ''
  try { await api.put(`/invoices/${row.id}/status`, {status}); notice.value = `Invoice ${row.invoice_number} updated.`; await load() }
  catch (e) { error.value = failure(e) }
}
onMounted(load)
</script>

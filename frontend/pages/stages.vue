<script setup lang="ts">
const role = useRole()
const { data, refresh, error } = await useAsyncData('stages', () => ops('stages'))
const msg = ref(''); const err = ref('')
const reason = ref('')
const form = reactive<Record<string, string>>({})
const staged = computed(() => Object.entries(data.value || {}).filter(([k]) => ['A-03', 'A-04', 'A-05', 'A-06', 'A-07', 'A-08'].includes(k)))
async function override(action: string) {
  err.value = ''; msg.value = ''
  try { await ops(`stages/${action}/override`, { method: 'POST', body: { stage: form[action], reason: reason.value } }); msg.value = `${action} set to ${form[action]}`; await refresh() }
  catch (e: any) { err.value = e?.statusMessage || e?.data?.statusMessage || 'Not allowed' }
}
async function kill() {
  if (!confirm('Move every action type to shadow now?')) return
  err.value = ''
  try { await ops('kill_switch', { method: 'POST', body: { reason: reason.value || 'kill switch from dashboard' } }); msg.value = 'Kill switch active: every action type is in shadow'; await refresh() }
  catch (e: any) { err.value = e?.statusMessage || 'Not allowed' }
}
</script>

<template>
  <div>
    <h1>Shadow mode and staged autonomy</h1>
    <p class="sub">Every action type starts in shadow (FR-16). Promotion needs 200 decisions at the current stage with at least 95% agreement and no critical disagreement; demotion happens above 3% errors over 100 or on any critical failure (A6). Lowering a stage and the kill switch are immediate; raising one needs the Chief Compliance Officer (A7).</p>
    <div v-if="msg" class="notice">{{ msg }}</div>
    <div v-if="err || error" class="notice bad">{{ err || error?.statusMessage }}</div>
    <div class="table-wrap" v-if="data"><table>
      <thead><tr><th>Action</th><th>Stage</th><th>Max</th><th>Decisions at stage</th><th>Agreement</th><th>Critical</th><th>Error rate (100)</th><th>Last change</th><th v-if="role?.can.kill_switch">Override</th></tr></thead>
      <tbody>
        <tr v-for="[k, s] in staged" :key="k">
          <td>{{ k }}</td><td><span class="pill" :class="(s as any).stage">{{ (s as any).stage }}</span></td><td class="muted">{{ (s as any).max_stage }}</td>
          <td class="num">{{ (s as any).cases }} / 200</td><td class="num">{{ fmtPct((s as any).agreement) }}</td><td class="num">{{ (s as any).critical_disagreements }}</td>
          <td class="num">{{ fmtPct((s as any).error_rate_last_100) }}</td><td class="muted">{{ (s as any).reason }}</td>
          <td v-if="role?.can.kill_switch"><div class="row"><select v-model="form[k]"><option disabled value="">stage</option><option>shadow</option><option>approval</option><option>autonomous</option></select>
            <button :disabled="!form[k] || reason.length < 5" @click="override(k)">Set</button></div></td>
        </tr>
      </tbody></table></div>
    <div v-if="role?.can.kill_switch" class="card" style="margin-top:16px">
      <div class="row"><input v-model="reason" placeholder="Reason (required, logged)" style="flex:1" /><button class="danger" @click="kill">Kill switch: everything to shadow</button></div>
      <p class="muted" style="margin:8px 0 0;font-size:13px">Kill switch active: {{ staged[0] ? (staged[0][1] as any).kill_switch : false }}. Every change is written to the audit log with your role and the policy version.</p>
    </div>
  </div>
</template>

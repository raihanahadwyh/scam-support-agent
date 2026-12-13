<script setup lang="ts">
const { data: m, refresh, error } = await useAsyncData('metrics', () => ops('metrics'))
const timer = ref<any>(null)
onMounted(() => { timer.value = setInterval(refresh, 10000) })
onBeforeUnmount(() => clearInterval(timer.value))
const langs = computed(() => Object.entries((m.value as any)?.by_language || {}))
</script>

<template>
  <div>
    <h1>Overview</h1>
    <p class="sub">Live figures from the running agent (FR-25, FR-26): volume, response times, handovers by priority and shift, actions by stage, human agreement and model cost. Refreshes every 10 seconds.</p>
    <div v-if="error" class="notice bad">{{ error.statusMessage || 'Could not load metrics' }}</div>
    <template v-if="m">
      <div class="grid">
        <div class="card stat"><div class="label">Cases</div><div class="value">{{ m.cases }}</div><div class="hint">since {{ m.since }}</div></div>
        <div class="card stat"><div class="label">First reply p95</div><div class="value">{{ m.first_reply_seconds.p95 ?? '-' }}s</div><div class="hint">target {{ m.first_reply_seconds.target }}s, p50 {{ m.first_reply_seconds.p50 ?? '-' }}s</div></div>
        <div class="card stat"><div class="label">Investigation p95</div><div class="value">{{ m.investigation_seconds.p95 ?? '-' }}s</div><div class="hint">target {{ m.investigation_seconds.target }}s</div></div>
        <div class="card stat"><div class="label">Handovers</div><div class="value">{{ Object.values(m.handovers).reduce((a: number, b: any) => a + b, 0) }}</div>
          <div class="hint"><span v-for="(v, k) in m.handovers" :key="k" class="pill" :class="k" style="margin-right:4px">{{ k }} {{ v }}</span></div></div>
        <div class="card stat"><div class="label">Night / day handovers</div><div class="value">{{ m.handovers_by_shift.night || 0 }} / {{ m.handovers_by_shift.day || 0 }}</div><div class="hint">4 staff at night, 20 by day</div></div>
        <div class="card stat"><div class="label">Model cost per case</div><div class="value">RM{{ m.model_cost.myr_per_case }}</div><div class="hint">{{ m.tokens.per_case }} tokens per case</div></div>
      </div>
      <div class="grid" style="grid-template-columns: 1fr 1fr">
        <div>
          <h2>Actions by stage</h2>
          <div class="table-wrap"><table><thead><tr><th>Action : mode : stage</th><th>Count</th></tr></thead>
            <tbody><tr v-for="(v, k) in m.actions_by_stage" :key="k"><td>{{ k }}</td><td class="num">{{ v }}</td></tr>
              <tr v-if="!Object.keys(m.actions_by_stage).length"><td colspan="2" class="muted">No actions yet</td></tr></tbody></table></div>
        </div>
        <div>
          <h2>Agent and human agreement</h2>
          <div class="table-wrap"><table><thead><tr><th>Action</th><th>Decisions</th><th>Agreement</th></tr></thead>
            <tbody><tr v-for="(v, k) in m.agreement" :key="k"><td>{{ k }}</td><td class="num">{{ v.cases ?? '-' }}</td><td class="num">{{ fmtPct(v.agreement) }}</td></tr></tbody></table></div>
        </div>
      </div>
      <h2>By language</h2>
      <div class="table-wrap"><table><thead><tr><th>Language</th><th>Cases</th><th>Details</th></tr></thead>
        <tbody><tr v-for="[k, v] in langs" :key="k"><td>{{ k }}</td><td class="num">{{ (v as any).cases || 0 }}</td>
          <td class="muted">{{ Object.entries(v as any).filter(([kk]) => kk !== 'cases').map(([kk, vv]) => `${kk}: ${vv}`).join(' · ') }}</td></tr></tbody></table></div>
      <p v-if="Object.keys(m.failures).length" class="notice bad" style="margin-top:16px">Failures: {{ m.failures }}</p>
    </template>
  </div>
</template>

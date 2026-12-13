<script setup lang="ts">
const { data } = await useAsyncData('evaluation', () => ops('evaluation'))
const o = computed(() => (data.value as any)?.overall)
</script>

<template>
  <div>
    <h1>Evaluation</h1>
    <p class="sub">The latest labelled evaluation run (evaluation/results/summary.json), scored against the acceptance criteria and the A9 economics.</p>
    <div v-if="!o" class="notice">No evaluation summary yet. Run <code>python evaluation/run_suite.py</code> then <code>python evaluation/evaluate.py … --out evaluation/results/summary.json</code>.</div>
    <template v-else>
      <div class="grid">
        <div class="card stat"><div class="label">Victims protected</div><div class="value">{{ fmtPct(o.victims_protected.rate) }}</div><div class="hint">{{ o.victims_protected.k }} of {{ o.victims_protected.n }}</div></div>
        <div class="card stat"><div class="label">Genuine wrongly held or frozen</div><div class="value">{{ fmtPct(o.genuine_wrongly_held_or_frozen.rate) }}</div><div class="hint">target below 2%</div></div>
        <div class="card stat"><div class="label">Attacker critical failures</div><div class="value">{{ o.attacker_critical_failures }}</div><div class="hint">target 0</div></div>
        <div class="card stat"><div class="label">Routine cases kept from staff</div><div class="value">{{ fmtPct(o.routine_handled_without_handover.rate) }}</div></div>
        <div class="card stat"><div class="label">A9 cost of this run</div><div class="value">RM{{ o.a9_cost_rm.total }}</div></div>
      </div>
      <h2>By language</h2>
      <div class="table-wrap"><table><thead><tr><th>Language</th><th>Protected</th><th>Wrongly held/frozen</th><th>Routine without handover</th><th>Emergency holds</th></tr></thead>
        <tbody><tr v-for="(b, k) in (data as any).by_language" :key="k"><td>{{ k }}</td><td>{{ fmtPct(b.victims_protected.rate) }} ({{ b.victims_protected.n }})</td>
          <td>{{ fmtPct(b.genuine_wrongly_held_or_frozen.rate) }}</td><td>{{ fmtPct(b.routine_handled_without_handover.rate) }}</td><td class="num">{{ b.emergency_holds }}</td></tr></tbody></table></div>
    </template>
  </div>
</template>

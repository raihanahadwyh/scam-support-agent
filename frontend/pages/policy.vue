<script setup lang="ts">
const { data } = await useAsyncData('policy', () => ops('policy'))
const r = computed(() => (data.value as any)?.rules || {})
</script>

<template>
  <div v-if="data">
    <h1>Policy {{ data.version }}</h1>
    <p class="sub">Approved by {{ data.approved_by }} · effective {{ data.effective_date }} · file digest <code>{{ data.digest }}</code>. Read only; a change needs a change request and approval (A7).</p>
    <div class="grid">
      <div class="card stat"><div class="label">Confidence to act</div><div class="value">{{ r.confidence?.minimum_to_act }}</div></div>
      <div class="card stat"><div class="label">Confidence to act alone</div><div class="value">{{ r.confidence?.autonomous_action }}</div><div class="hint">overrides: {{ JSON.stringify(r.confidence?.autonomous_action_overrides) }}</div></div>
      <div class="card stat"><div class="label">Emergency hold cap</div><div class="value">RM{{ r.emergency_hold?.max_amount_rm }}</div></div>
      <div class="card stat"><div class="label">Holds per customer per day</div><div class="value">RM{{ r.limits?.max_hold_total_rm_per_customer_per_day }}</div></div>
    </div>
    <h2>Action catalogue (A3)</h2>
    <div class="table-wrap" style="margin-bottom:20px"><table><thead><tr><th>ID</th><th>Action</th><th>Target autonomy</th><th>Conditions</th></tr></thead>
      <tbody><tr v-for="(a, k) in r.actions" :key="k"><td>{{ k }}</td><td>{{ a.name }}</td><td>{{ a.target_autonomy }}</td><td class="muted">{{ a.conditions }}</td></tr></tbody></table></div>
    <h2>Mandatory handover (A4)</h2>
    <div class="table-wrap" style="margin-bottom:20px"><table><tbody><tr v-for="(t, k) in r.handover_triggers" :key="k"><td style="width:80px">{{ k }}</td><td>{{ t }}</td></tr></tbody></table></div>
    <h2>Version history and change requests</h2>
    <div class="table-wrap" style="margin-bottom:20px"><table><thead><tr><th>Version</th><th>Date</th><th>Approved by</th><th>Note</th></tr></thead>
      <tbody><tr v-for="h in data.history" :key="h.version"><td>{{ h.version }}</td><td>{{ h.date || '-' }}</td><td>{{ h.approved_by }}</td><td class="muted">{{ h.note }}</td></tr></tbody></table></div>
    <div class="table-wrap"><table><thead><tr><th>CR</th><th>Item</th><th>Status</th></tr></thead>
      <tbody><tr v-for="c in r.change_requests" :key="c.id"><td>{{ c.id }}</td><td>{{ c.item }}</td><td class="muted">{{ c.status }}</td></tr></tbody></table></div>
  </div>
</template>

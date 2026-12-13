<script setup lang="ts">
const { data, error } = await useAsyncData('cases', () => ops<any[]>('cases'))
const q = ref('')
const rows = computed(() => (data.value || []).filter((c: any) => !q.value || c.case_id.toLowerCase().includes(q.value.toLowerCase())))
</script>

<template>
  <div>
    <h1>Cases</h1>
    <p class="sub">Every case the agent has handled, built from the audit log alone. Open one to replay what the agent saw, decided and did (FR-23).</p>
    <div v-if="error" class="notice bad">{{ error.statusMessage || 'Your role cannot read the audit trail' }}</div>
    <div class="row" style="margin-bottom:12px"><input v-model="q" placeholder="Filter by case ID" /></div>
    <div class="table-wrap"><table>
      <thead><tr><th>Case</th><th>Language</th><th>First</th><th>Last</th><th>Records</th><th>Handover</th><th>Actions and proposals</th></tr></thead>
      <tbody>
        <tr v-for="c in rows" :key="c.case_id">
          <td><NuxtLink :to="`/cases/${c.case_id}`">{{ c.case_id }}</NuxtLink></td><td>{{ c.language || '-' }}</td>
          <td class="muted">{{ c.first }}</td><td class="muted">{{ c.last }}</td><td class="num">{{ c.records }}</td>
          <td><span v-if="c.handover" class="pill" :class="c.handover">{{ c.handover }}</span></td>
          <td class="muted">{{ c.actions.join(', ') }}</td>
        </tr>
      </tbody></table></div>
  </div>
</template>

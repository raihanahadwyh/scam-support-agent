<script setup lang="ts">
const result = ref<any>(null)
const busy = ref(false)
const caseId = ref('')
const exported = ref('')
async function verify() { busy.value = true; try { result.value = await ops('audit/verify') } finally { busy.value = false } }
async function exportCase() { exported.value = await ops('audit/export', { query: caseId.value ? { case_id: caseId.value } : {} }) as any }
onMounted(verify)
</script>

<template>
  <div>
    <h1>Audit trail</h1>
    <p class="sub">The log is a SHA-256 hash chain (FR-22) plus a keyed ledger kept apart from it, so edited, removed, reordered and re-hashed records are all detected. Records hold tokens, never raw personal data (FR-24).</p>
    <div class="card" style="margin-bottom:16px">
      <div class="row"><button class="primary" :disabled="busy" @click="verify">Run tamper check</button>
        <span v-if="result && result.ok" class="ok">Intact: {{ result.records }} records, head {{ (result.head || '').slice(0, 16) }}…</span>
        <span v-else-if="result" class="bad">Broken at record {{ result.first_broken_record }} ({{ result.check }} check)</span></div>
    </div>
    <div class="card">
      <div class="row"><input v-model="caseId" placeholder="Case ID (empty = all)" /><button @click="exportCase">Export JSON lines</button></div>
      <pre v-if="exported" style="margin-top:12px">{{ exported.split('\n').slice(0, 200).join('\n') }}</pre>
    </div>
  </div>
</template>

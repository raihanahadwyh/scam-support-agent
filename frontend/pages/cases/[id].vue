<script setup lang="ts">
const route = useRoute()
const id = computed(() => String(route.params.id))
const { data, error } = await useAsyncData(() => `replay-${id.value}`, () => ops(`replay/${id.value}`))
</script>

<template>
  <div>
    <NuxtLink to="/cases">&larr; All cases</NuxtLink>
    <h1 style="margin-top:10px">Case {{ id }}</h1>
    <p class="sub">Rebuilt from the audit log alone: each line is one record with its actor, policy rule and version, model and prompt version, stage, confidence and outcome, explained in plain words (NFR-07).</p>
    <div v-if="error" class="notice bad">{{ error.statusMessage }}</div>
    <ul v-if="data" class="timeline">
      <li v-for="row in data.timeline" :key="row.n">
        <div class="muted">#{{ row.n }}</div>
        <div><div>{{ row.time }}</div><div class="actor">{{ row.actor }}</div></div>
        <div><span v-if="row.stage" class="pill" :class="row.stage">{{ row.stage }}</span><div class="actor">{{ row.policy }}</div></div>
        <div>{{ row.explanation }}<div class="actor">{{ row.action }} · {{ row.model }} · conf {{ row.confidence ?? '-' }} · hash {{ row.hash }}</div></div>
      </li>
    </ul>
  </div>
</template>

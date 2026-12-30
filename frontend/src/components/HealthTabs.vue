<script setup>
// The switch at the top of the three Health pages. It keeps the day you were looking at.
import { useRoute } from 'vue-router'

const props = defineProps({ day: String, today: String })
const route = useRoute()
const TABS = [{ to: '/health', t: 'Food & steps' }, { to: '/train', t: 'Training' }, { to: '/body', t: 'Body' }]
const link = (to) => (to !== '/body' && props.day && props.day < props.today ? `${to}?day=${props.day}` : to)
</script>

<template>
  <nav class="seg" aria-label="Health pages">
    <RouterLink v-for="x in TABS" :key="x.to" :to="link(x.to)" :class="{ on: route.path === x.to }" :aria-current="route.path === x.to ? 'page' : undefined">{{ x.t }}</RouterLink>
  </nav>
</template>

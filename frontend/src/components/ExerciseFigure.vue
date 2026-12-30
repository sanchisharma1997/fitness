<script setup>
// A moving drawing of an exercise. "still" shows the start (or, with "end", the finish) without moving.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { VIEW, draw, snugView } from '../figure'

const props = defineProps({ exercise: Object, still: Boolean, end: Boolean, snug: Boolean, label: String })
const view = computed(() => (props.snug ? snugView(props.exercise) : VIEW))
const last = computed(() => props.exercise.poses.length - 1)
const t = ref(props.end ? last.value : 0)
const parts = computed(() => draw(props.exercise, props.still ? (props.end ? last.value : 0) : t.value))
let frame = 0
onMounted(() => {
  if (props.still) return
  const MOVE = 1100 // from one pose to the next
  const HOLD = 450
  const began = performance.now()
  const step = (now) => {
    const legs = last.value * 2 // there and back
    const at = Math.max(0, now - began) % (legs * (MOVE + HOLD))
    const n = Math.floor(at / (MOVE + HOLD))
    const x = Math.min(1, (at % (MOVE + HOLD)) / MOVE)
    const eased = x < 0.5 ? 2 * x * x : 1 - (2 - 2 * x) ** 2 / 2
    t.value = n < last.value ? n + eased : legs - n - eased
    frame = requestAnimationFrame(step)
  }
  frame = requestAnimationFrame(step)
})
onBeforeUnmount(() => cancelAnimationFrame(frame))
</script>

<template>
  <svg :viewBox="view" role="img" :aria-label="label" :aria-hidden="label ? undefined : true">
    <template v-for="(s, i) in parts" :key="i">
      <line v-if="s.tag === 'line'" :x1="s.x1" :y1="s.y1" :x2="s.x2" :y2="s.y2" :stroke-width="s.w" :class="s.c" stroke-linecap="round" />
      <circle v-else :cx="s.cx" :cy="s.cy" :r="s.r" :class="s.c" />
    </template>
  </svg>
</template>

<style scoped>
svg { display: block; width: 100%; height: auto; }
.body { --c: rgb(var(--v-theme-primary)); }
.far { --c: color-mix(in srgb, rgb(var(--v-theme-primary)) 50%, rgb(var(--v-theme-surface))); }
.shirt { --c: rgb(var(--v-theme-secondary)); }
.plate { --c: rgb(var(--v-theme-on-surface)); }
.steel { --c: #8a9aa5; }
.gear, .floor { --c: rgba(var(--v-theme-on-surface), .22); }
line { stroke: var(--c); }
circle { fill: var(--c); }
</style>

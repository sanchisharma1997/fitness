<script setup>
// One measurement over time: a thin line, and a pop-up for any point (touch, mouse or arrow keys).
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { parseYmd } from '../api'

const props = defineProps({ points: { type: Array, required: true }, unit: String, label: String }) // [{ day, value }]
const box = ref(null)
const width = ref(320)
const at = ref(null)
watch(() => props.points, () => (at.value = null))
const H = 128
const PAD = { l: 38, r: 14, t: 12, b: 22 }
let watcher
onMounted(() => {
  watcher = new ResizeObserver(([e]) => (width.value = Math.max(200, e.contentRect.width)))
  watcher.observe(box.value)
})
onBeforeUnmount(() => watcher?.disconnect())

const range = computed(() => {
  const v = props.points.map((p) => p.value)
  const lo = Math.min(...v)
  const hi = Math.max(...v)
  const pad = Math.max((hi - lo) * 0.2, hi * 0.01, 0.5) // a tiny change shouldn't look like a cliff
  return [lo - pad, hi + pad]
})
const t = (d) => parseYmd(d).getTime()
const yOf = (v) => {
  const [lo, hi] = range.value
  return PAD.t + (1 - (v - lo) / (hi - lo)) * (H - PAD.t - PAD.b)
}
const dots = computed(() => {
  const first = t(props.points[0].day)
  const span = t(props.points.at(-1).day) - first
  return props.points.map((p) => ({
    ...p,
    x: PAD.l + (span ? (t(p.day) - first) / span : 0.5) * (width.value - PAD.l - PAD.r),
    y: yOf(p.value),
  }))
})
const line = computed(() => dots.value.map((p, i) => `${i ? 'L' : 'M'}${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' '))
const grid = computed(() => {
  const [lo, hi] = range.value
  return [0.1, 0.5, 0.9].map((f) => lo + f * (hi - lo)).map((v) => {
    const text = v.toFixed(hi - lo < 5 ? 1 : 0)
    return { y: yOf(Number(text)), text } // the line sits exactly where its label says
  })
})
const date = (d, year) => parseYmd(d).toLocaleDateString(undefined, { day: 'numeric', month: 'short', ...(year ? { year: 'numeric' } : {}) })
const shown = computed(() => (at.value === null ? null : dots.value[at.value]))
function near(ev) {
  const x = ev.clientX - box.value.getBoundingClientRect().left
  at.value = dots.value.reduce((best, p, i) => (Math.abs(p.x - x) < Math.abs(dots.value[best].x - x) ? i : best), 0)
}
function key(ev) {
  const step = { ArrowLeft: -1, ArrowRight: 1 }[ev.key]
  if (!step) return
  ev.preventDefault()
  at.value = Math.max(0, Math.min(dots.value.length - 1, (at.value ?? dots.value.length) + step))
}
</script>

<template>
  <div ref="box" class="box">
    <svg :width="width" :height="H" tabindex="0" role="img" :aria-label="`${label}: ${points.length} entries, newest ${points.at(-1).value} ${unit}`"
      @pointermove="near" @pointerdown="near" @pointerleave="at = null" @keydown="key" @blur="at = null">
      <g v-for="g in grid" :key="g.y"><line :x1="PAD.l" :x2="width - PAD.r" :y1="g.y" :y2="g.y" class="grid" /><text :x="PAD.l - 6" :y="g.y + 4" text-anchor="end">{{ g.text }}</text></g>
      <text :x="dots[0].x" :y="H - 4">{{ date(dots[0].day) }}</text>
      <text :x="dots.at(-1).x" :y="H - 4" text-anchor="end">{{ date(dots.at(-1).day) }}</text>
      <line v-if="shown" :x1="shown.x" :x2="shown.x" :y1="PAD.t" :y2="H - PAD.b" class="cross" />
      <path :d="line" class="line" />
      <template v-for="(p, i) in dots" :key="p.day">
        <circle v-if="dots.length <= 20 || i === dots.length - 1 || i === at" :cx="p.x" :cy="p.y" :r="i === at ? 6 : 4.5" class="dot" />
      </template>
    </svg>
    <div v-if="shown" class="tip" :style="{ left: Math.min(width - 70, Math.max(70, shown.x)) + 'px' }"><b>{{ shown.value }} {{ unit }}</b> {{ date(shown.day, true) }}</div>
  </div>
</template>

<style scoped>
.box { position: relative; width: 100%; }
svg { display: block; touch-action: pan-y; }
svg:focus { outline: none; }
svg:focus-visible { outline: 3px solid #ffb703; border-radius: 8px; }
text { font: 600 11px Nunito, sans-serif; fill: rgb(var(--v-theme-on-surface)); opacity: .75; }
.grid { stroke: rgb(var(--v-theme-on-surface)); opacity: .12; }
.cross { stroke: rgb(var(--v-theme-on-surface)); opacity: .4; }
.line { fill: none; stroke: rgb(var(--v-theme-chart)); stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
.dot { fill: rgb(var(--v-theme-chart)); stroke: rgb(var(--v-theme-surface)); stroke-width: 2; }
.tip { position: absolute; top: -18px; transform: translateX(-50%); white-space: nowrap; pointer-events: none; font-size: 12px; padding: 4px 10px; border-radius: 10px; background: rgb(var(--v-theme-on-surface)); color: rgb(var(--v-theme-surface)); }
</style>

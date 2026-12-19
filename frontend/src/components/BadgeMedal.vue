<script setup>
// One badge: gold once earned, grey with a ring that fills up until then.
import { computed } from 'vue'

const props = defineProps({ emoji: String, earned: Boolean, progress: { type: Number, default: 0 }, size: { type: Number, default: 72 } })
const AROUND = 2 * Math.PI * 46
const dash = computed(() => `${AROUND * Math.min(1, Math.max(0, props.progress))} ${AROUND}`)
</script>

<template>
  <div class="medal" :class="{ earned }" :style="{ width: size + 'px', height: size + 'px', fontSize: size * 0.46 + 'px' }" aria-hidden="true">
    <svg v-if="!earned" viewBox="0 0 100 100">
      <circle cx="50" cy="50" r="46" class="track" />
      <circle v-if="progress > 0" cx="50" cy="50" r="46" class="fill" :stroke-dasharray="dash" />
    </svg>
    <span>{{ emoji }}</span>
  </div>
</template>

<style scoped>
.medal { position: relative; display: grid; place-items: center; border-radius: 50%; line-height: 1; background: rgb(var(--v-theme-surface-variant)); flex-shrink: 0; }
.medal span { filter: grayscale(1); opacity: .45; }
.medal.earned { background: radial-gradient(circle at 32% 26%, #ffe9a8, #ffb703 62%, #f29f05); box-shadow: inset 0 0 0 4px rgba(255, 255, 255, .45), 0 4px 0 #d98b00; }
.medal.earned span { filter: none; opacity: 1; }
svg { position: absolute; inset: 0; transform: rotate(-90deg); }
circle { fill: none; stroke-width: 7; }
.track { stroke: rgba(var(--v-theme-primary), .16); }
.fill { stroke: rgb(var(--v-theme-secondary)); stroke-linecap: round; transition: stroke-dasharray .6s; }
</style>

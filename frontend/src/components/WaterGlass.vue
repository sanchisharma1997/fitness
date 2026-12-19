<script setup>
import { computed } from 'vue'

const props = defineProps({
  value: { type: Number, default: 0 },
  target: { type: Number, default: 10 },
  color: { type: String, default: '#1aa7ec' },
  size: { type: Number, default: 120 },
  tappable: { type: Boolean, default: false },
})
const emit = defineEmits(['tap'])

const uid = 'g' + Math.random().toString(36).slice(2, 8)
const frac = computed(() => Math.min(props.value / Math.max(props.target, 1), 1))
// glass interior spans y=16..136; water top moves with progress
const top = computed(() => 136 - 116 * frac.value)
const full = computed(() => props.value >= props.target)
</script>

<template>
  <svg
    :width="size"
    :height="size * 1.35"
    viewBox="0 0 110 148"
    :role="tappable ? 'button' : 'img'"
    :aria-label="`${value} of ${target} glasses`"
    class="glass"
    :class="{ full, tappable }"
    :tabindex="tappable ? 0 : undefined"
    @click="tappable && emit('tap')"
    @keydown.enter.space.prevent="tappable && emit('tap')"
  >
    <defs>
      <clipPath :id="uid">
        <path d="M14 12 H96 L86 138 Q85 142 80 142 H30 Q25 142 24 138 Z" />
      </clipPath>
    </defs>
    <g :clip-path="`url(#${uid})`">
      <rect x="0" y="0" width="110" height="148" class="air" />
      <g class="water" :style="{ transform: `translateY(${top}px)` }">
        <path
          class="wave back"
          :fill="color"
          opacity=".45"
          d="M-110 6 q27.5 -10 55 0 t55 0 t55 0 t55 0 t55 0 V160 H-110 Z"
        />
        <path
          class="wave"
          :fill="color"
          d="M-110 8 q27.5 10 55 0 t55 0 t55 0 t55 0 t55 0 V160 H-110 Z"
        />
        <circle v-if="value" class="bubble" cx="40" cy="60" r="3" fill="#fff" opacity=".6" />
        <circle v-if="value" class="bubble b2" cx="66" cy="80" r="2" fill="#fff" opacity=".6" />
      </g>
    </g>
    <path
      d="M14 12 H96 L86 138 Q85 142 80 142 H30 Q25 142 24 138 Z"
      fill="none"
      class="rim"
      stroke-width="4"
      stroke-linejoin="round"
    />
    <path d="M24 24 L31 126" stroke="#fff" stroke-width="5" stroke-linecap="round" opacity=".55" />
    <g v-if="full" class="star" transform="translate(84 6)">
      <path
        d="M14 0 L18 9 L28 10 L20.5 16.5 L23 26 L14 21 L5 26 L7.5 16.5 L0 10 L10 9 Z"
        fill="#ffb703"
        stroke="#fff"
        stroke-width="2"
      />
    </g>
  </svg>
</template>

<style scoped>
.glass { overflow: visible; display: block; }
.air { fill: rgb(var(--v-theme-surface-variant)); }
.rim { stroke: rgb(var(--v-theme-on-surface)); opacity: .8; }
.glass.tappable { cursor: pointer; transition: transform .12s; -webkit-tap-highlight-color: transparent; }
.glass:focus { outline: none; }
.glass:focus-visible { outline: 3px solid #ffb703; outline-offset: 4px; border-radius: 12px; }
.glass.tappable:hover { transform: scale(1.04) rotate(-2deg); }
.glass.tappable:active { transform: scale(.94); }
.glass.full .rim { stroke: #ffb703; opacity: 1; }
.water { transition: transform .7s cubic-bezier(.3, 1.4, .5, 1); }
.wave { animation: slosh 2.6s linear infinite; }
.wave.back { animation-duration: 3.8s; animation-direction: reverse; }
.bubble { animation: rise 3s ease-in infinite; }
.b2 { animation-delay: 1.3s; }
.star { animation: pop .5s cubic-bezier(.3, 1.8, .5, 1); transform-box: fill-box; }
@keyframes slosh { to { transform: translateX(110px); } }
@keyframes rise { 0% { transform: translateY(40px); opacity: 0 } 30% { opacity: .7 } 100% { transform: translateY(-50px); opacity: 0 } }
@keyframes pop { from { transform: translate(84px, 6px) scale(0) rotate(-90deg); } }
</style>

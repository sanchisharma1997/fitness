<script setup>
// The mascot: a water drop in a sports headband who can't sit still. Used in the top bar and on the landing page.
defineProps({
  size: { type: Number, default: 60 },
  color: { type: String, default: '#1aa7ec' },
  wiggle: { type: Boolean, default: true },
  band: { type: String, default: '#ff6b4a' },
})
</script>

<template>
  <svg :width="size" :height="size" viewBox="0 0 64 64" aria-hidden="true" class="drop" :class="{ wiggle }">
    <g class="arm left"><path d="M15 40 Q7 36 6 27" /></g>
    <g class="arm right"><path d="M49 40 Q57 36 58 27" /></g>
    <path d="M32 4C32 4 14 27 14 40a18 18 0 0 0 36 0C50 27 32 4 32 4z" :fill="color" stroke="#fff" stroke-width="2.5" stroke-linejoin="round" />
    <ellipse cx="28" cy="17" rx="1.8" ry="4" fill="#fff" opacity=".55" transform="rotate(26 28 17)" />
    <path d="M46 28 L54 22 L53.5 27.5 L57 31 Z" :fill="band" stroke="#fff" stroke-width="1.2" stroke-linejoin="round" />
    <path d="M19 24 Q32 28.5 45 24 L47.6 30.4 Q32 35 16.4 30.4 Z" :fill="band" stroke="#fff" stroke-width="1.2" stroke-linejoin="round" />
    <g class="eyes" fill="#0b2533"><circle cx="26" cy="39" r="2.8" /><circle cx="38" cy="39" r="2.8" /></g>
    <circle cx="21" cy="44" r="2.4" fill="#ff6b4a" opacity=".55" /><circle cx="43" cy="44" r="2.4" fill="#ff6b4a" opacity=".55" />
    <path d="M27 45 Q32 51 37 45" fill="none" stroke="#0b2533" stroke-width="2.4" stroke-linecap="round" />
  </svg>
</template>

<style scoped>
.drop { overflow: visible; display: block; flex-shrink: 0; }
.arm path { fill: none; stroke: #fff; stroke-width: 4; stroke-linecap: round; }
.wiggle { animation: sway 1.4s ease-in-out infinite; transform-origin: 50% 95%; }
.wiggle .arm { animation: wave .7s ease-in-out infinite alternate; transform-box: fill-box; }
.wiggle .arm.left { transform-origin: 100% 100%; }
.wiggle .arm.right { transform-origin: 0 100%; animation-direction: alternate-reverse; }
.wiggle .eyes { animation: blink 3.6s infinite; transform-box: fill-box; transform-origin: center; }
@keyframes sway { 0%, 100% { transform: rotate(-7deg); } 50% { transform: rotate(7deg) scaleY(.96); } }
@keyframes wave { from { transform: rotate(-16deg); } to { transform: rotate(16deg); } }
@keyframes blink { 0%, 94%, 100% { transform: scaleY(1); } 97% { transform: scaleY(.1); } }
@media (prefers-reduced-motion: reduce) { .wiggle, .wiggle .arm, .wiggle .eyes { animation: none; } }
</style>

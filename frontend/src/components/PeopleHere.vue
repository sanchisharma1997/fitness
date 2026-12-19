<script setup>
// Snapchat-style: friends who have this chat open pop up above the typing bar,
// peek and wiggle, and show typing dots while they type. They sink away when they leave.
import { ref, watch } from 'vue'

const props = defineProps({ here: { type: Array, default: () => [] } })
const hello = ref('') // "Raj popped in 👋" for a moment
let helloTimer
const seen = new Set()
const WAVES = ['👀', '👋', '😄', '💧', '✨', '🙌']
const wave = (p) => WAVES[p.id % WAVES.length]

watch(() => props.here.map((p) => p.id).join(','), () => {
  const fresh = props.here.filter((p) => !seen.has(p.id))
  props.here.forEach((p) => seen.add(p.id))
  for (const id of [...seen]) if (!props.here.some((p) => p.id === id)) seen.delete(id)
  if (fresh.length) {
    hello.value = `${fresh.map((p) => p.name.split(' ')[0]).join(' & ')} popped in 👋`
    clearTimeout(helloTimer)
    helloTimer = setTimeout(() => (hello.value = ''), 2600)
  }
})
</script>

<template>
  <div class="here" aria-live="polite">
    <Transition name="hello"><div v-if="hello" class="hello">{{ hello }}</div></Transition>
    <TransitionGroup name="peek" tag="div" class="faces">
      <div v-for="(p, i) in here" :key="p.id" class="face" :style="{ '--d': i * 0.12 + 's', '--tilt': (i % 2 ? 8 : -8) + 'deg' }" :aria-label="`${p.name} is ${p.typing ? 'typing' : 'here'}`">
        <div class="bubble" :class="{ typing: p.typing }">
          <template v-if="p.typing"><span /><span /><span /></template>
          <template v-else>{{ wave(p) }}</template>
        </div>
        <div class="ava" :style="{ background: p.color }">
          <img v-if="p.picture" :src="p.picture" alt="" referrerpolicy="no-referrer" />
          <b v-else>{{ p.name[0].toUpperCase() }}</b>
        </div>
        <div class="nm">{{ p.name.split(' ')[0] }}</div>
      </div>
    </TransitionGroup>
  </div>
</template>

<style scoped>
.here { position: absolute; left: max(12px, calc(50% - 348px)); bottom: calc(100% + 4px); z-index: 5; pointer-events: none; }
.faces { display: flex; gap: 6px; align-items: flex-end; }
.face { display: flex; flex-direction: column; align-items: center; animation: bob 2.4s ease-in-out infinite; animation-delay: var(--d); }
.ava { width: 46px; height: 46px; border-radius: 50%; border: 3px solid #fff; box-shadow: 0 4px 14px rgba(0, 0, 0, .22); display: grid; place-items: center; overflow: hidden; color: #fff; font-size: 20px; }
.ava img { width: 100%; height: 100%; object-fit: cover; }
.nm { font-size: 11px; font-weight: 800; background: #fff; border-radius: 8px; padding: 0 6px; margin-top: -6px; box-shadow: 0 2px 6px rgba(0, 0, 0, .15); color: #333; }
.bubble { background: #fff; border-radius: 14px 14px 14px 4px; padding: 2px 8px; font-size: 16px; margin-bottom: 4px; box-shadow: 0 2px 8px rgba(0, 0, 0, .15); align-self: flex-start; transform: translateX(18px); min-height: 26px; display: flex; align-items: center; gap: 3px; }
.bubble.typing span { width: 6px; height: 6px; border-radius: 50%; background: #888; animation: dot 1s infinite; }
.bubble.typing span:nth-child(2) { animation-delay: .15s; }
.bubble.typing span:nth-child(3) { animation-delay: .3s; }
.hello { position: absolute; bottom: 92px; left: 0; white-space: nowrap; background: rgb(var(--v-theme-accent)); color: #222; font-weight: 800; font-size: 13px; padding: 4px 12px; border-radius: 99px; box-shadow: 0 4px 12px rgba(0, 0, 0, .18); }

/* popping in: shoot up from below the typing bar with a springy overshoot */
.peek-enter-active { animation: pop .55s cubic-bezier(.34, 1.7, .5, 1) both; animation-delay: var(--d); }
.peek-leave-active { transition: transform .35s ease-in, opacity .35s; }
.peek-leave-to { transform: translateY(90px) scale(.6); opacity: 0; }
.peek-move { transition: transform .3s; }
.hello-enter-active, .hello-leave-active { transition: all .3s; }
.hello-enter-from, .hello-leave-to { opacity: 0; transform: translateY(8px) scale(.9); }

@keyframes pop {
  0% { transform: translateY(110px) scale(.3) rotate(var(--tilt)); opacity: 0; }
  60% { opacity: 1; }
  100% { transform: translateY(0) scale(1) rotate(0); opacity: 1; }
}
@keyframes bob { 0%, 100% { transform: translateY(0) rotate(0); } 25% { transform: translateY(-3px) rotate(-3deg); } 75% { transform: translateY(-1px) rotate(3deg); } }
@keyframes dot { 0%, 100% { opacity: .25; transform: translateY(0); } 50% { opacity: 1; transform: translateY(-3px); } }
@media (prefers-reduced-motion: reduce) { .face, .peek-enter-active, .bubble.typing span { animation: none; } }
</style>

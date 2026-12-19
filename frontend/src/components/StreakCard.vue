<script setup>
// My streak on the Today page: the flame, the last 7 days, shields, and what's left to do today.
import { computed, ref, watch } from 'vue'
import { api, parseYmd, session } from '../api'
import { chime } from '../fun'
import { mine } from '../myWater'
import BadgeParty from './BadgeParty.vue'

const props = defineProps({ version: Number }) // goes up whenever something was logged
const s = ref(null)
let request = 0

async function load() {
  const me = ++request
  const before = s.value
  const now = await api('/me/streak').catch(() => null) // not critical: the rest of the page still works
  if (!now || me !== request) return
  s.value = now
  if (before && !before.today.good && now.today.good) {
    chime()
    const shield = now.shields > before.shields ? ' You earned a shield 🛡️' : ''
    mine.message = `${plural(now.current)} in a row, ${session.user?.name || 'you'}! 🔥${shield}`
  }
}
watch(() => [props.version, mine.saved], load, { immediate: true })

const plural = (n) => `${n} day${n === 1 ? '' : 's'}`
const left = computed(() => s.value.today.need - s.value.today.met)
const broke = computed(() => !s.value.current && s.value.best > 0)
const savedYesterday = computed(() => s.value.days.at(-2)?.state === 'shield')
const line = computed(() => {
  const { today, current } = s.value
  if (today.good) return today.met === today.total ? 'Every goal done today. Wow!' : "Today's in the bag!"
  const more = `${left.value} more goal${left.value === 1 ? '' : 's'}`
  if (current) return `${more} today to keep it going`
  return broke.value ? `Fresh start: ${more} today and you're back` : `${more} today to light your flame`
})
const FACE = { good: '🔥', shield: '🛡️', missed: '·', open: '', none: '' }
const SAYS = { good: 'good day', shield: 'saved by a shield', missed: 'missed', open: 'still going', none: 'nothing yet' }
const dayName = (d, weekday) => parseYmd(d).toLocaleDateString(undefined, { weekday })
</script>

<template>
  <v-card v-if="s" class="chunky pa-5 streak" :class="{ lit: s.today.good }" elevation="0">
    <div class="d-flex align-center ga-3">
      <div class="fire" :class="{ lit: s.today.good, warm: s.current }" aria-hidden="true">🔥</div>
      <div class="flex-grow-1" style="min-width: 0">
        <h2 class="fun-title mb-0">{{ s.current ? `${s.current}-day streak` : 'My streak' }}</h2>
        <div class="text-body-2">{{ line }}</div>
      </div>
      <div v-if="s.shields" class="shields" :title="`${s.shields} shield${s.shields === 1 ? '' : 's'}: each one saves your streak if you miss a day`">
        <span aria-hidden="true">{{ '🛡️'.repeat(s.shields) }}</span><span class="sr">{{ s.shields }} shields</span>
      </div>
    </div>

    <ol class="week">
      <li v-for="(d, i) in s.days" :key="d.day" :class="[d.state, { now: i === 6 }]">
        <span aria-hidden="true">{{ dayName(d.day, 'narrow') }}</span>
        <i aria-hidden="true">{{ d.state === 'open' ? `${s.today.met}/${s.today.need}` : FACE[d.state] }}</i>
        <span class="sr">{{ dayName(d.day, 'long') }}: {{ SAYS[d.state] }}</span>
      </li>
    </ol>

    <p v-if="savedYesterday" class="text-body-2 mb-1">🛡️ A shield saved your streak yesterday.</p>
    <p class="text-caption text-medium-emphasis mb-0">
      <template v-if="s.good_days">Best {{ plural(s.best) }} · {{ plural(s.good_days) }} in total. </template>
      <template v-if="s.to_next_shield">{{ s.shields ? 'Next' : 'A' }} shield in {{ plural(s.to_next_shield) }}: it covers one missed day.</template>
      <template v-else>Your shields are full. Each covers one missed day.</template>
    </p>
    <v-btn to="/badges" variant="tonal" size="small" class="mt-3" prepend-icon="mdi-medal">My badges: {{ s.badges.earned }} of {{ s.badges.total }}</v-btn>
    <BadgeParty :badges="s.badges.new" />
  </v-card>
</template>

<style scoped>
.streak { transition: background .4s; }
.streak.lit { background: linear-gradient(160deg, rgba(255, 183, 3, .22), rgb(var(--v-theme-surface)) 60%); }
.fire { font-size: 44px; line-height: 1; filter: grayscale(1); opacity: .5; }
.fire.warm { filter: none; opacity: .85; }
.fire.lit { filter: none; opacity: 1; animation: flick 1.2s ease-in-out infinite; }
@keyframes flick { 50% { transform: scale(1.12) rotate(-4deg); } }
.shields { font-size: 24px; white-space: nowrap; }
.week { list-style: none; padding: 0; margin: 14px 0 10px; display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 6px; text-align: center; font-size: 12px; font-weight: 700; }
.week i { display: grid; place-items: center; height: 38px; margin-top: 4px; border-radius: 12px; font-style: normal; font-size: 18px; background: rgb(var(--v-theme-surface-variant)); }
.week .good i { background: #ffb703; }
.week .shield i { background: rgba(var(--v-theme-primary), .3); }
.week .now i { outline: 2px solid rgb(var(--v-theme-secondary)); }
.week .open i { font-size: 13px; }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
</style>

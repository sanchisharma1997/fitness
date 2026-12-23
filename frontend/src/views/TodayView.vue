<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { api, session, setUser, addDays, mondayOf, parseYmd } from '../api'
import { mine, loadMine, entryFor, sip } from '../myWater'
import { hourNow, todayYmd } from '../clock'
import WaterGlass from '../components/WaterGlass.vue'
import HabitTiles from '../components/HabitTiles.vue'
import StreakCard from '../components/StreakCard.vue'
import NextUp from '../components/NextUp.vue'
import AddedNews from '../components/AddedNews.vue'
import FlashCard from '../components/FlashCard.vue'
import PhoneHealthCard from '../components/PhoneHealthCard.vue'
import { inApp } from '../phone'

const today = ref(todayYmd())
const day = ref(today.value)
const groups = ref([])
const added = ref([]) // groups a friend put me in
const party = ref(false)
const ready = ref(false) // the server knows which day it is for this person
const error = ref('')
const needsHealth = ref(false)
const logged = ref(0) // tells the streak card to look again

onMounted(async () => {
  try {
    const me = await api('/me')
    setUser(me.user)
    today.value = me.today
    day.value = me.today
    groups.value = me.groups
    added.value = me.added_to
    ready.value = true
    needsHealth.value = !me.has_health_profile
    await loadMine()
  } catch (e) {
    error.value = e.message
  }
})
watch(() => mine.celebrate, () => {
  party.value = true
  setTimeout(() => (party.value = false), 1800)
})

const target = computed(() => session.user?.daily_target || 10)
const e = computed(() => entryFor(day.value))
const week = computed(() => Array.from({ length: 7 }, (_, i) => addDays(mondayOf(today.value), i)))
const NAMES = ['M', 'T', 'W', 'T', 'F', 'S', 'S']
const weekTotal = computed(() => week.value.reduce((a, d) => a + entryFor(d).glasses, 0))
const stars = computed(() => week.value.filter((d) => entryFor(d).glasses >= target.value).length)
const hour = hourNow()
const hello = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'
const PLAN = [
  { to: 1, when: 'Upon waking' }, { to: 3, when: 'Morning' }, { to: 6, when: 'Pre-lunch & afternoon' },
  { to: 8, when: 'Post-walk / evening' }, { to: 10, when: 'Dinner & herbal tea' },
]
const nextUp = computed(() => {
  if (day.value !== today.value) return null
  return PLAN.find((p) => e.value.glasses < Math.round((p.to / 10) * target.value)) || null
})
const label = computed(() =>
  day.value === today.value ? 'today' : parseYmd(day.value).toLocaleDateString(undefined, { weekday: 'long' })
)
</script>

<template>
  <section class="band">
    <v-container class="narrow">
      <p class="font-weight-bold mb-1">{{ hello }}, {{ session.user?.name }}</p>
      <h1 class="fun-title">
        {{ e.glasses >= target ? 'Goal smashed!' : e.glasses ? 'Keep it flowing' : 'Time for a glass?' }}
      </h1>
      <div class="d-flex ga-2 flex-wrap">
        <v-chip color="accent" variant="flat" prepend-icon="mdi-star">{{ stars }} water star{{ stars === 1 ? '' : 's' }} this week</v-chip>
        <v-chip color="secondary" variant="flat" prepend-icon="mdi-water">{{ (weekTotal * 0.25).toFixed(1) }} L this week</v-chip>
      </div>
    </v-container>
  </section>

  <v-container class="lift narrow d-grid">
    <v-alert v-if="error" type="error" variant="tonal" rounded="lg">{{ error }}</v-alert>
    <AddedNews :news="added" @left="(id) => (groups = groups.filter((g) => g.id !== id))" />
    <PhoneHealthCard v-if="inApp" gentle />

    <!-- my glass -->
    <v-card class="chunky pa-5 text-center hero-card" :class="{ party }" elevation="0" :style="{ '--c': session.user?.color || '#1aa7ec' }">
      <div v-if="party" class="splash" aria-hidden="true"><i v-for="n in 14" :key="n" :style="{ '--a': n * 26 + 'deg' }"></i></div>
      <div class="week">
        <button v-for="(d, i) in week" :key="d" class="wd" :class="{ on: d === day, hit: entryFor(d).glasses >= target, future: d > today }"
          :disabled="d > today" :aria-label="`Show ${parseYmd(d).toLocaleDateString(undefined, { weekday: 'long' })}`" @click="day = d">
          <span>{{ NAMES[i] }}</span>
          <v-icon v-if="entryFor(d).glasses >= target" icon="mdi-star" size="16" />
          <b v-else>{{ d > today ? '' : entryFor(d).glasses }}</b>
        </button>
      </div>

      <WaterGlass :value="e.glasses" :target="target" :color="session.user?.color" :size="150" tappable class="mx-auto my-3" @tap="sip(day, 1)" />
      <p class="text-medium-emphasis text-body-2 mb-1"><v-icon icon="mdi-gesture-tap" size="16" /> Tap the glass to take a sip</p>

      <p class="count"><b>{{ e.glasses }}</b> / {{ target }} <span class="text-medium-emphasis">glasses {{ label }}</span></p>
      <v-progress-linear :model-value="(e.glasses / target) * 100" :color="e.glasses >= target ? 'accent' : session.user?.color" height="14" rounded class="my-2" />
      <p class="text-medium-emphasis text-body-2">
        {{ (e.glasses * 0.25).toFixed(2).replace(/\.?0+$/, '') }} L
        <template v-if="e.teas"> · incl. {{ e.teas }} herbal tea{{ e.teas > 1 ? 's' : '' }}</template>
        <template v-if="nextUp"> · next up: <b>{{ nextUp.when }}</b></template>
      </p>

      <div class="actions">
        <v-btn size="large" height="56" :color="session.user?.color || 'primary'" variant="flat" prepend-icon="mdi-cup-water" class="grow" @click="sip(day, 1)">+ Glass</v-btn>
        <v-btn size="large" height="56" color="success" variant="tonal" prepend-icon="mdi-tea" @click="sip(day, 1, true)">Tea</v-btn>
        <v-btn height="56" width="56" variant="tonal" icon="mdi-undo" :disabled="!e.glasses" aria-label="Oops, take one away" @click="sip(day, -1)" />
      </div>
    </v-card>

    <NextUp v-if="ready" />

    <v-card v-if="needsHealth" class="chunky pa-5" elevation="0" to="/health/setup">
      <div class="d-flex align-center ga-3">
        <v-icon icon="mdi-heart-pulse" size="40" color="secondary" />
        <div>
          <div class="fun-title text-h6">Set up your health profile</div>
          <p class="text-medium-emphasis text-body-2 mb-0">Height, weight, food and workouts, so we can count your day. <v-icon icon="mdi-lock" size="14" /> Only you can see it.</p>
        </div>
      </div>
    </v-card>

    <StreakCard v-if="ready" :version="logged" />

    <HabitTiles v-if="ready" :day="day" :today="today" @changed="logged++" />

    <FlashCard />

    <!-- my groups -->
    <div>
      <div class="d-flex align-center mb-2">
        <h2 class="fun-title">Your groups</h2>
        <v-spacer />
        <v-btn to="/groups" variant="text" append-icon="mdi-arrow-right">All</v-btn>
      </div>
      <v-card v-if="!groups.length" class="pa-5 text-center chunky" elevation="0" to="/groups">
        <v-icon icon="mdi-account-group" size="40" color="secondary" />
        <div class="fun-title text-h6 mt-1">Start a group</div>
        <p class="text-medium-emphasis text-body-2 mb-0">Bring your friends, family, teammates or office. Every glass you log shows up in all your groups.</p>
      </v-card>
      <v-list v-else class="bg-transparent pa-0">
        <v-list-item v-for="g in groups" :key="g.id" :to="'/groups/' + g.id" class="gitem chunky mb-2" rounded="xl" :title="g.name"
          :subtitle="`${g.members} ${g.members === 1 ? 'person' : 'people'} · you're ${g.role === 'member' ? 'a member' : 'the ' + g.role}`">
          <template #prepend><v-avatar color="primary"><v-icon icon="mdi-waves" /></v-avatar></template>
          <template #append><v-icon icon="mdi-chevron-right" /></template>
        </v-list-item>
      </v-list>
    </div>
  </v-container>
</template>

<style scoped>
.narrow { max-width: 640px; }
.d-grid { display: grid; gap: 20px; grid-template-columns: minmax(0, 1fr); }
.hero-card { position: relative; overflow: hidden; }
.week { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 6px; }
.wd {
  display: grid; place-items: center; gap: 2px; padding: 8px 0; border-radius: 14px; border: 2px solid transparent;
  background: rgb(var(--v-theme-surface-variant)); color: inherit; font: 700 13px Nunito, sans-serif; cursor: pointer; min-height: 52px;
}
.wd.on { border-color: rgb(var(--v-theme-secondary)); background: rgba(var(--v-theme-secondary), .12); }
.wd.hit { background: #ffb703; color: #3a2a00; }
.wd.future { opacity: .4; cursor: default; }
.count { font-size: 18px; margin: 0; }
.count b { font: 700 40px Fredoka, sans-serif; }
.actions { display: flex; gap: 8px; margin-top: 12px; }
.actions .grow { flex: 1 1 0; min-width: 0; }
.gitem { background: rgb(var(--v-theme-surface)); }
.party { animation: wiggle .5s; }
.splash { position: absolute; left: 50%; top: 40%; pointer-events: none; z-index: 2; }
.splash i {
  position: absolute; width: 14px; height: 18px; background: var(--c); border-radius: 50% 50% 50% 50% / 60% 60% 40% 40%;
  transform: rotate(var(--a)); animation: burst 1.1s ease-out forwards;
}
.splash i:nth-child(3n) { background: #ffb703; }
.splash i:nth-child(4n) { background: #ff6b4a; }
@keyframes burst { to { transform: rotate(var(--a)) translateY(-170px) scale(.4); opacity: 0; } }
@keyframes wiggle { 30% { transform: rotate(-1.5deg) scale(1.02) } 60% { transform: rotate(1.5deg) } }
</style>

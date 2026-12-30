<script setup>
// Measure a run, walk, ride or hike with the phone's GPS and save it as a workout.
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '../api'
import { chime } from '../fun'
import { dayOf } from '../clock'
import { SPORTS, begin, canTrack, carryOn, finish, pause, pickUp, reset, startTime, track } from '../gps'
import { EFFORTS } from '../training'

const emit = defineEmits(['saved']) // the day it was added to
const sport = ref('run')
const effort = ref(null)
const busy = ref(false)
const error = ref('')
const asking = ref(false)
const pocket = ref(false) // a black screen that ignores touches, for running with the phone in a pocket
onMounted(pickUp)

const km = computed(() => track.metres / 1000)
const two = (n) => String(n).padStart(2, '0')
const clock = computed(() => {
  const s = Math.floor(track.ms / 1000)
  return `${s >= 3600 ? Math.floor(s / 3600) + ':' : ''}${two(Math.floor((s % 3600) / 60))}:${two(s % 60)}`
})
const speed = computed(() => {
  if (km.value < 0.05) return '--'
  if (track.sport === 'cycle') return `${(km.value / (track.ms / 3600000)).toFixed(1)} km/h`
  const s = Math.round(track.ms / 1000 / km.value)
  return s > 3599 ? '--' : `${Math.floor(s / 60)}:${two(s % 60)} /km`
})
const minutes = computed(() => Math.min(600, Math.round(track.ms / 60000)))

function start() {
  effort.value = null
  error.value = ''
  begin(sport.value)
}
async function save() {
  busy.value = true
  error.value = ''
  try {
    const day = dayOf(startTime())
    const far = Math.round(km.value * 100) / 100
    await api('/me/workouts', { method: 'POST', body: { day, kind: track.sport, workout_minutes: minutes.value, effort: effort.value, ...(far >= 0.05 ? { distance_km: Math.min(500, far) } : {}) } })
    chime()
    reset()
    emit('saved', day)
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
function drop() {
  asking.value = false
  reset()
}

// Pocket mode: hold the button for a second to get out, so a pocket can't press anything
const holding = ref(false)
let hold = null
function press() {
  holding.value = true
  hold = setTimeout(() => { pocket.value = false; holding.value = false }, 900)
}
function letGo() {
  clearTimeout(hold)
  holding.value = false
}
onBeforeUnmount(letGo)
</script>

<template>
  <v-card v-if="canTrack" class="chunky pa-5" elevation="0">
    <template v-if="track.state === 'idle'">
      <h2 class="fun-title mb-1">Track with GPS</h2>
      <p class="text-body-2 text-medium-emphasis mb-3">Measures how far and how fast you go. Your route is never saved or sent anywhere.</p>
      <div class="d-flex flex-wrap ga-2 mb-3">
        <v-chip v-for="(s, key) in SPORTS" :key="key" :prepend-icon="s.icon" :color="sport === key ? 'primary' : undefined" :variant="sport === key ? 'flat' : 'outlined'" :aria-pressed="sport === key" @click="sport = key">{{ s.name }}</v-chip>
      </div>
      <v-btn color="secondary" size="large" block prepend-icon="mdi-play" @click="start">Start</v-btn>
    </template>

    <template v-else>
      <div class="d-flex align-center mb-2">
        <h2 class="fun-title mb-0"><v-icon :icon="SPORTS[track.sport].icon" color="secondary" class="mr-1" />{{ track.state === 'done' ? 'Well done!' : SPORTS[track.sport].name }}</h2>
        <v-spacer />
        <v-chip v-if="track.state === 'on'" size="small" variant="tonal" :color="track.signal === 'good' ? 'success' : 'warning'" :prepend-icon="track.signal === 'good' ? 'mdi-crosshairs-gps' : 'mdi-crosshairs-question'">{{ { good: 'GPS on', weak: 'Weak signal', waiting: 'Finding you' }[track.signal] }}</v-chip>
        <v-chip v-else-if="track.state === 'paused'" size="small" variant="tonal">Paused</v-chip>
      </div>
      <div class="nums">
        <div class="wide"><b>{{ km.toFixed(2) }}</b><span>km</span></div>
        <div><b>{{ clock }}</b><span>time</span></div>
        <div><b>{{ speed }}</b><span>{{ track.sport === 'cycle' ? 'speed' : 'pace' }}</span></div>
      </div>
      <p v-if="track.gap" class="text-body-2 mt-3 mb-0">The app was off the screen for a while, so part of the distance is a straight line or missing. The time is right.</p>

      <template v-if="track.state === 'on'">
        <div class="d-flex ga-2 mt-4">
          <v-btn class="flex-grow-1" size="large" color="secondary" prepend-icon="mdi-pause" @click="pause">Pause</v-btn>
          <v-btn size="large" variant="tonal" prepend-icon="mdi-lock" @click="pocket = true">Pocket</v-btn>
        </div>
        <p class="text-caption text-medium-emphasis mt-3 mb-0">Keep this app on the screen: phones stop sharing GPS when it's off. "Pocket" turns the screen black and ignores touches.</p>
      </template>
      <div v-else-if="track.state === 'paused'" class="d-flex ga-2 mt-4">
        <v-btn class="flex-grow-1" size="large" variant="tonal" prepend-icon="mdi-play" @click="carryOn">Carry on</v-btn>
        <v-btn class="flex-grow-1" size="large" color="secondary" prepend-icon="mdi-flag-checkered" @click="finish">Finish</v-btn>
      </div>
      <template v-else>
        <template v-if="minutes >= 1">
          <p class="font-weight-bold mt-4 mb-2">How did it feel? <span class="text-medium-emphasis font-weight-regular">(optional)</span></p>
          <div class="d-flex flex-wrap ga-2">
            <v-chip v-for="e in EFFORTS" :key="e.v" :color="effort === e.v ? 'primary' : undefined" :variant="effort === e.v ? 'flat' : 'outlined'" :aria-pressed="effort === e.v" @click="effort = effort === e.v ? null : e.v">{{ e.e }}&nbsp; {{ e.t }}</v-chip>
          </div>
        </template>
        <p v-else class="text-body-2 mt-3 mb-0">That was under half a minute, so there's nothing to save.</p>
        <div class="d-flex mt-4">
          <v-btn variant="text" @click="minutes >= 1 ? (asking = true) : reset()">Don't save</v-btn>
          <v-spacer />
          <v-btn v-if="minutes >= 1" color="secondary" size="large" :loading="busy" @click="save">Save workout</v-btn>
        </div>
      </template>
    </template>
    <v-alert v-if="track.error || error" type="warning" variant="tonal" density="compact" rounded="lg" class="mt-3">{{ track.error || error }}</v-alert>

    <v-dialog v-model="asking" max-width="380">
      <v-card class="pa-5">
        <h2 class="fun-title mb-2">Throw this one away?</h2>
        <p>{{ km.toFixed(2) }} km in {{ clock }} won't be saved.</p>
        <div class="d-flex"><v-btn variant="text" @click="asking = false">Keep it</v-btn><v-spacer /><v-btn color="error" variant="flat" @click="drop">Throw away</v-btn></div>
      </v-card>
    </v-dialog>

    <Teleport to="body">
      <div v-if="pocket" class="pocket" @contextmenu.prevent>
        <b>{{ km.toFixed(2) }} km</b><span>{{ clock }}</span>
        <button type="button" :class="{ holding }" @pointerdown="press" @pointerup="letGo" @pointerleave="letGo" @pointercancel="letGo" @keydown.enter="pocket = false">Hold to unlock</button>
      </div>
    </Teleport>
  </v-card>
</template>

<style scoped>
.nums { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; text-align: center; }
.nums > div { background: rgb(var(--v-theme-surface-variant)); border-radius: 16px; padding: 10px 6px; }
.nums b { display: block; font: 700 26px/1.15 Fredoka, sans-serif; font-variant-numeric: tabular-nums; }
.nums span { font-size: 14px; opacity: .8; }
.nums .wide { grid-column: 1 / -1; }
.nums .wide b { font-size: 54px; }
.pocket { position: fixed; inset: 0; z-index: 9999; background: #000; color: #8a9aa5; display: grid; place-content: center; justify-items: center; gap: 10px; touch-action: none; user-select: none; -webkit-user-select: none; }
.pocket b { font: 700 40px Fredoka, sans-serif; }
.pocket span { font-size: 22px; font-variant-numeric: tabular-nums; }
.pocket button { margin-top: 60px; min-height: 64px; padding: 0 34px; border-radius: 99px; border: 2px solid #44525b; background: transparent; color: #8a9aa5; font: 700 17px Nunito, sans-serif; transition: background .9s linear; }
.pocket button.holding { background: #2c4a5a; }
</style>

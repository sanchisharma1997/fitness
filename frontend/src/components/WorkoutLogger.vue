<script setup>
// Log or change one workout: pick it, say how long, save. Everything else is optional.
import { computed, reactive, ref, watch } from 'vue'
import { api } from '../api'
import { chime } from '../fun'
import { guideFor } from '../exercises'
import { EFFORTS, effortOf, kinds, loadTraining, pace, time, training } from '../training'
import HowTo from './HowTo.vue'

const open = defineModel({ type: Boolean })
const props = defineProps({ day: String, workout: Object }) // workout: the one to change, or nothing for a new one
const emit = defineEmits(['saved'])

const kind = ref(null)
const search = ref('')
const group = ref(null)
const more = ref(false)
const busy = ref(false)
const error = ref('')
const f = reactive({ minutes: 30, effort: null, exercises: [], distance_km: null, repeats: null, work_s: null, rest_s: null, count: null, note: '' })
const data = computed(() => training.data)
const k = computed(() => kinds.value[kind.value])
const showing = ref(null) // the exercise they want to see
const simple = computed(() => data.value?.level === 'easy' && !props.workout) // easy level: just minutes

watch(open, async (v) => {
  if (!v) return
  search.value = ''
  group.value = null
  error.value = ''
  kind.value = null
  try {
    if (!data.value) await loadTraining()
    if (props.workout) edit(props.workout)
  } catch (e) {
    error.value = e.message
  }
})

function fill(w) {
  Object.assign(f, {
    minutes: w.minutes, effort: w.effort ? effortOf(w.effort).v : null,
    exercises: (w.exercises || []).map((e) => ({ ...e, kg: e.kg || null })), distance_km: w.distance_km || null,
    repeats: w.intervals?.repeats || null, work_s: w.intervals?.work_s || null, rest_s: w.intervals?.rest_s || null,
    count: w.count || null, note: w.note || '',
  })
}
function edit(w) {
  kind.value = w.kind
  fill(w)
  more.value = !!(w.exercises || w.distance_km || w.intervals || w.count || w.note) || data.value.level === 'hardcore'
}
function pick(key) {
  const last = data.value.recent.find((r) => r.kind === key)
  kind.value = key
  error.value = ''
  if (props.workout) return // changing the kind keeps what they typed
  fill({ minutes: last?.minutes || data.value.usual_minutes, effort: last?.effort })
  more.value = data.value.level === 'hardcore'
  if (more.value && k.value.detail === 'strength') addExercise()
}

// ---------- finding one ----------
const mine = computed(() => [...new Set([...data.value.favourites, ...data.value.recent.map((r) => r.kind), ...data.value.usual])].slice(0, 8).map((x) => kinds.value[x]))
const found = computed(() => {
  const words = (search.value || '').trim().toLowerCase().split(/\s+/).filter(Boolean)
  if (!words.length) return (data.value.library.find((g) => g.key === group.value)?.kinds || []).map((x) => kinds.value[x.key])
  return data.value.library.flatMap((g) => g.kinds.filter((x) => words.every((w) => `${x.name} ${g.name}`.toLowerCase().includes(w))))
})
const starred = (key) => data.value.favourites.includes(key)
async function star(key) {
  const next = starred(key) ? data.value.favourites.filter((x) => x !== key) : [...data.value.favourites, key]
  try {
    data.value.favourites = (await api('/me/train/settings', { method: 'PUT', body: { favourites: next } })).favourites
  } catch (e) {
    error.value = e.message
  }
}

// ---------- saving ----------
function addExercise() {
  const last = f.exercises.at(-1)
  f.exercises.push({ name: null, sets: last?.sets || 3, reps: last?.reps || 10, kg: null })
}
const num = (v) => (v === '' || v === null || v === undefined ? null : Number(v))
const shownPace = computed(() => pace(kind.value, f.minutes, num(f.distance_km)))
async function save() {
  error.value = ''
  const keep = more.value && !simple.value
  const body = { kind: kind.value, workout_minutes: f.minutes, effort: f.effort }
  if (keep) {
    body.note = f.note || ''
    if (k.value.detail === 'strength') {
      body.exercises = f.exercises.filter((e) => e.name?.trim()).map((e) => ({ name: e.name.trim().slice(0, 40), sets: num(e.sets), reps: num(e.reps), kg: num(e.kg) || 0 }))
    } else if (k.value.detail === 'cardio') {
      body.distance_km = num(f.distance_km)
      if (num(f.repeats) && num(f.work_s)) body.intervals = { repeats: num(f.repeats), work_s: num(f.work_s), rest_s: num(f.rest_s) || 0 }
      else if (num(f.repeats) || num(f.work_s)) return (error.value = 'For intervals, add how many and how long each one was')
    } else if (k.value.detail === 'count') body.count = num(f.count)
  }
  busy.value = true
  try {
    const r = props.workout
      ? await api('/me/workouts/' + props.workout.id, { method: 'PUT', body })
      : await api('/me/workouts', { method: 'POST', body: { ...body, day: props.day } })
    chime()
    open.value = false
    emit('saved', r)
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <v-dialog v-model="open" max-width="520" scrollable>
    <v-card class="pa-5">
      <v-card-text v-if="data" class="pa-0 body">
        <!-- 1. which one? -->
        <template v-if="!k">
          <h2 class="fun-title mb-3">What did you do?</h2>
          <v-text-field v-model="search" :placeholder="`Search ${Object.keys(kinds).length} workouts`" aria-label="Search workouts" prepend-inner-icon="mdi-magnify" clearable hide-details @click:clear="search = ''" />

          <template v-if="!search?.trim()">
            <p v-if="!group" class="font-weight-bold mt-4 mb-2">Yours</p>
            <div v-if="!group" class="picks">
              <button v-for="x in mine" :key="x.key" type="button" class="pick" @click="pick(x.key)"><v-icon :icon="x.icon" size="24" color="secondary" /><span>{{ x.name }}</span></button>
            </div>
            <p class="font-weight-bold mt-4 mb-2">All workouts</p>
            <div class="d-flex flex-wrap ga-2">
              <v-chip v-for="g in data.library" :key="g.key" :color="group === g.key ? 'primary' : undefined" :variant="group === g.key ? 'flat' : 'outlined'" :aria-pressed="group === g.key" @click="group = group === g.key ? null : g.key">{{ g.emoji }}&nbsp; {{ g.name }}</v-chip>
            </div>
          </template>

          <ul v-if="found.length" class="list mt-3">
            <li v-for="x in found" :key="x.key">
              <button type="button" class="row" @click="pick(x.key)"><v-icon :icon="x.icon" size="22" /> <span>{{ x.name }}</span></button>
              <v-btn :icon="starred(x.key) ? 'mdi-star' : 'mdi-star-outline'" :color="starred(x.key) ? 'accent' : undefined" variant="text" :aria-label="starred(x.key) ? `Remove ${x.name} from favourites` : `Add ${x.name} to favourites`" @click="star(x.key)" />
            </li>
          </ul>
          <p v-else-if="search?.trim()" class="text-body-2 mt-4 mb-0">Nothing called that. Try "Any sport" or "Home workout".</p>
        </template>

        <!-- 2. how long, how hard -->
        <template v-else>
          <div class="d-flex align-center ga-2 mb-3">
            <v-btn icon="mdi-arrow-left" variant="text" size="small" class="ml-n2" aria-label="Pick another workout" @click="kind = null" />
            <v-icon :icon="k.icon" size="28" color="secondary" />
            <h2 class="fun-title mb-0 flex-grow-1">{{ k.name }}</h2>
            <v-btn :icon="starred(k.key) ? 'mdi-star' : 'mdi-star-outline'" :color="starred(k.key) ? 'accent' : undefined" variant="text" :aria-label="starred(k.key) ? 'Remove from favourites' : 'Add to favourites'" @click="star(k.key)" />
          </div>

          <div class="d-flex align-center justify-center ga-3">
            <v-btn icon="mdi-minus" variant="tonal" aria-label="5 minutes less" :disabled="f.minutes <= 5" @click="f.minutes = Math.max(5, f.minutes - 5)" />
            <div class="big" aria-live="polite">{{ time(f.minutes) }}</div>
            <v-btn icon="mdi-plus" variant="tonal" aria-label="5 minutes more" :disabled="f.minutes >= 600" @click="f.minutes = Math.min(600, f.minutes + 5)" />
          </div>
          <div class="d-flex flex-wrap justify-center ga-2 mt-3">
            <v-chip v-for="m in [15, 30, 45, 60, 90, 120]" :key="m" :color="f.minutes === m ? 'primary' : undefined" :variant="f.minutes === m ? 'flat' : 'outlined'" @click="f.minutes = m">{{ time(m) }}</v-chip>
          </div>

          <p class="font-weight-bold mt-5 mb-2">How did it feel? <span class="text-medium-emphasis font-weight-regular">(optional)</span></p>
          <div class="efforts">
            <button v-for="e in EFFORTS" :key="e.v" type="button" class="effort" :class="{ on: f.effort === e.v }" :aria-pressed="f.effort === e.v" @click="f.effort = f.effort === e.v ? null : e.v">
              <span aria-hidden="true">{{ e.e }}</span><b>{{ e.t }}</b><small>{{ e.hint }}</small>
            </button>
          </div>

          <template v-if="!simple">
            <v-btn variant="text" class="px-0 mt-4" :append-icon="more ? 'mdi-chevron-up' : 'mdi-chevron-down'" :aria-expanded="more" @click="more = !more; more && k.detail === 'strength' && !f.exercises.length && addExercise()">{{ more ? 'Details' : 'Add details' }}</v-btn>
            <div v-if="more">
              <template v-if="k.detail === 'strength'">
                <div v-for="(e, i) in f.exercises" :key="i" class="ex">
                  <v-combobox v-model="e.name" :items="data.exercises" label="Exercise" variant="outlined" rounded="lg" density="comfortable" hide-details class="name" maxlength="40" />
                  <v-btn icon="mdi-close" size="small" variant="text" :aria-label="`Remove ${e.name || 'exercise'}`" @click="f.exercises.splice(i, 1)" />
                  <v-btn v-if="guideFor(e.name)" variant="text" size="small" color="primary" prepend-icon="mdi-play-circle-outline" class="how" @click="showing = guideFor(e.name)">How to do it</v-btn>
                  <div class="three">
                    <v-text-field v-model="e.sets" type="number" inputmode="numeric" min="1" label="Sets" hide-details />
                    <v-text-field v-model="e.reps" type="number" inputmode="numeric" min="1" label="Reps" hide-details />
                    <v-text-field v-model="e.kg" type="number" inputmode="decimal" min="0" step="0.5" label="kg" hide-details />
                  </div>
                </div>
                <v-btn v-if="f.exercises.length < 25" variant="tonal" size="small" prepend-icon="mdi-plus" class="mb-4" @click="addExercise">Add exercise</v-btn>
              </template>
              <template v-else-if="k.detail === 'cardio'">
                <div class="d-flex align-center ga-3 mb-4 mt-1">
                  <v-text-field v-model="f.distance_km" type="number" inputmode="decimal" min="0" step="0.1" label="Distance" suffix="km" hide-details />
                  <b class="pace">{{ shownPace }}</b>
                </div>
                <p class="text-body-2 font-weight-bold mb-2">Intervals <span class="text-medium-emphasis font-weight-regular">(if you did any)</span></p>
                <div class="three mb-4">
                  <v-text-field v-model="f.repeats" type="number" inputmode="numeric" min="1" label="How many" hide-details />
                  <v-text-field v-model="f.work_s" type="number" inputmode="numeric" min="5" label="Work, sec" hide-details />
                  <v-text-field v-model="f.rest_s" type="number" inputmode="numeric" min="0" label="Rest, sec" hide-details />
                </div>
              </template>
              <v-text-field v-else-if="k.detail === 'count'" v-model="f.count" type="number" inputmode="numeric" min="1" :label="k.count" hide-details class="mb-4 mt-1" />
              <p v-if="k.key === 'cricket_pace'" class="text-body-2 mb-4">Fast bowling is hard on the back. Give yourself a day off it between spells, and stop if something hurts.</p>
              <v-text-field v-model="f.note" label="Note to self" maxlength="300" hide-details />
            </div>
          </template>
        </template>
      </v-card-text>
      <div v-else-if="!error" class="text-center pa-6"><v-progress-circular indeterminate color="primary" /></div>

      <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mt-3">{{ error }}</v-alert>
      <div class="d-flex mt-4">
        <v-btn variant="text" @click="open = false">Cancel</v-btn>
        <v-spacer />
        <v-btn v-if="k" color="secondary" variant="flat" size="large" :loading="busy" @click="save">Save</v-btn>
      </div>
    </v-card>
    <HowTo v-model="showing" />
  </v-dialog>
</template>

<style scoped>
.body { overflow-x: hidden; scrollbar-gutter: stable; }
.picks { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; }
.pick, .effort { display: flex; align-items: center; gap: 10px; min-height: 52px; padding: 8px 12px; border-radius: 16px; border: 2px solid rgba(var(--v-theme-primary), .3); background: transparent; color: inherit; font: 700 15px/1.2 Nunito, sans-serif; text-align: left; cursor: pointer; }
.pick span, .row span { overflow-wrap: anywhere; min-width: 0; }
.pick:focus-visible, .row:focus-visible, .effort:focus-visible { outline: 3px solid #ffb703; outline-offset: 2px; }
.list { list-style: none; padding: 0; margin: 0; }
.list li { display: flex; align-items: center; border-bottom: 1px solid rgba(var(--v-theme-on-surface), .1); }
.row { flex: 1; min-width: 0; display: flex; align-items: center; gap: 12px; min-height: 48px; background: none; border: 0; color: inherit; font: 700 16px Nunito, sans-serif; text-align: left; cursor: pointer; }
.big { font: 700 34px Fredoka, sans-serif; flex: 0 1 5.2em; min-width: 0; text-align: center; white-space: nowrap; }
.efforts { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 8px; }
.effort { flex-direction: column; gap: 2px; text-align: center; padding: 8px 4px; font-size: 14px; }
.effort span { font-size: 24px; line-height: 1.2; }
.effort small { font-weight: 400; font-size: 12px; opacity: .8; }
.effort.on { border-color: rgb(var(--v-theme-secondary)); background: rgba(var(--v-theme-secondary), .16); }
.ex { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 10px 4px; align-items: center; margin: 4px 0 18px; }
.ex .three { grid-column: 1 / -1; }
.how { grid-column: 1 / -1; justify-self: start; margin: -4px 0; }
.three { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; }
.pace { min-width: 6em; }
</style>

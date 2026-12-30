<script setup>
// The daily log under the glass: food, moving, sleep and vitamins, each a tap or two.
// Alcohol (if switched on) and measurements sit apart because they never count as goals.
import { computed, reactive, ref, watch } from 'vue'
import { api, parseYmd, session } from '../api'
import { bloop, chime, unbloop } from '../fun'
import { entryFor } from '../myWater'
import HabitSettings from './HabitSettings.vue'
import VitaminList from './VitaminList.vue'
import DayWorkouts from './DayWorkouts.vue'

const props = defineProps({ day: String, today: String })
const emit = defineEmits(['changed']) // something that can count towards the streak was saved
const data = ref(null)
const error = ref('')
const open = reactive({ move: false, sleep: false, vitamins: false, settings: false })
const busy = ref(false)
let request = 0

async function load() {
  const mine = ++request
  try {
    const r = await api('/me/track/' + props.day)
    if (mine === request) data.value = r
  } catch (e) {
    if (mine === request) error.value = e.message
  }
}
watch(() => props.day, () => { data.value = null; load() }, { immediate: true })

// water comes from the glass on screen, so it's right even before the tap is saved
const goals = computed(() => (data.value?.goals || []).map((g) => {
  if (g.key !== 'water') return g
  const value = entryFor(props.day).glasses
  const target = session.user?.daily_target || g.target
  return { ...g, value, target, met: value >= target }
}))
const goal = computed(() => Object.fromEntries(goals.value.map((g) => [g.key, g])))
const met = computed(() => goals.value.filter((g) => g.met).length)
const allDone = computed(() => goals.value.length > 1 && met.value === goals.value.length)
const ICON = { water: '💧', protein: '💪', fiber: '🥦', move: '👟', sleep: '😴', vitamins: '💊' }
const NAME = { water: 'Water', protein: 'Protein', fiber: 'Fibre', move: 'Movement', sleep: 'Sleep', vitamins: 'Vitamins' }
const pct = (g) => (g?.target ? Math.min(100, (g.value / g.target) * 100) : 0)
const hm = (m) => `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ''}`
const weekday = computed(() => parseYmd(props.day).toLocaleDateString(undefined, { weekday: 'long' }))
const when = computed(() => (props.day === props.today ? 'today' : weekday.value))

async function change(path, body) {
  error.value = ''
  const before = met.value
  try {
    await api(path, { method: 'PUT', body })
    await load()
    emit('changed')
    if (met.value > before) chime()
    return true
  } catch (e) {
    error.value = e.message
    return false
  }
}

// ---------- moving ----------
const move = reactive({ steps: null })
function openMove() {
  move.steps = data.value.activity.steps || null
  open.move = true
}
async function saveMove() {
  busy.value = true
  const ok = await change('/me/activity/' + props.day, {
    steps: Math.max(0, Math.round(Number(move.steps) || 0)),
  })
  busy.value = false
  if (ok) open.move = false
}

// ---------- sleep ----------
const sleep = ref(420)
function openSleep() {
  sleep.value = data.value.sleep_minutes || data.value.targets.sleep
  open.sleep = true
}
async function saveSleep(minutes) {
  busy.value = true
  const ok = await change('/me/sleep/' + props.day, { minutes })
  busy.value = false
  if (ok) open.sleep = false
}

// ---------- vitamins ----------
async function take(s) {
  s.taken = !s.taken // show it straight away
  s.taken ? bloop(6) : unbloop()
  if (!(await change(`/me/supplements/${s.id}/day/${props.day}`, { taken: s.taken }))) s.taken = !s.taken
}

// ---------- alcohol: null = not logged, 0 = none ----------
const setDrinks = (n) => change('/me/alcohol/' + props.day, { drinks: n === null ? null : Math.max(0, Math.min(30, n)) })
</script>

<template>
  <div>
    <v-alert v-if="error" type="error" variant="tonal" rounded="lg" class="mb-3" closable @click:close="error = ''">{{ error }}</v-alert>

    <template v-if="data">
      <div class="d-flex align-center mb-2">
        <h2 class="fun-title mb-0">{{ allDone ? 'Full house! 🎉' : `${met} of ${goals.length} goals` }} <span class="when">{{ when }}</span></h2>
        <v-spacer />
        <v-btn icon="mdi-tune-variant" variant="text" size="small" aria-label="Choose what I track" @click="open.settings = true" />
      </div>
      <ul class="dots" aria-label="My goals">
        <li v-for="g in goals" :key="g.key" :class="{ met: g.met }">
          <span class="face" aria-hidden="true">{{ ICON[g.key] }}</span>
          <span class="sr">{{ NAME[g.key] }}: {{ g.met ? 'done' : 'not yet' }}</span>
          <v-icon v-if="g.met" icon="mdi-check-bold" size="13" class="tick" />
        </li>
      </ul>

      <div class="tiles">
        <RouterLink class="tile wide peach" :class="{ met: goal.fiber?.met && (!goal.protein || goal.protein.met) }" :to="`/health?day=${day}`">
          <div class="head"><span class="emo">🍛</span><b>Food</b><v-spacer /><span class="go">{{ data.food.calories ? `${Math.round(data.food.calories).toLocaleString()} kcal` : 'Add a meal' }}</span><v-icon icon="mdi-plus" class="plus" /></div>
          <div v-for="k in ['protein', 'fiber'].filter((x) => goal[x])" :key="k" class="mt-2">
            <div class="d-flex text-body-2"><span>{{ NAME[k] }}</span><v-spacer /><b>{{ goal[k].value }}</b>&nbsp;/ {{ goal[k].target }} g</div>
            <div class="bar"><i :class="{ ok: goal[k].met }" :style="{ width: pct(goal[k]) + '%' }" /></div>
          </div>
          <div v-if="!goal.protein && !goal.fiber && data.food.calories" class="sub mt-1">so far {{ when }}</div>
        </RouterLink>

        <button type="button" class="tile mint" :class="{ met: goal.move?.met }" @click="openMove">
          <div class="head"><span class="emo">👟</span><b>Move</b><v-spacer /><v-icon :icon="goal.move?.met ? 'mdi-check-bold' : 'mdi-plus'" class="plus" /></div>
          <div class="num">{{ data.activity.steps.toLocaleString() }}<small> steps</small></div>
          <div class="sub">{{ data.activity.workout_minutes ? `+ ${data.activity.workout_minutes} min workout` : data.activity.paused ? 'Training paused 🩹' : data.activity.rest ? 'Rest day 🛌' : `of ${data.targets.steps.toLocaleString()}, or ${data.targets.workout} min` }}</div>
        </button>

        <button type="button" class="tile grape" :class="{ met: goal.sleep?.met }" @click="openSleep">
          <div class="head"><span class="emo">😴</span><b>Sleep</b><v-spacer /><v-icon :icon="goal.sleep?.met ? 'mdi-check-bold' : 'mdi-plus'" class="plus" /></div>
          <div class="num">{{ data.sleep_minutes ? hm(data.sleep_minutes) : '–' }}</div>
          <div class="sub">{{ data.sleep_minutes ? `goal ${hm(data.targets.sleep)}` : 'How long last night?' }}</div>
        </button>

        <div class="tile wide sun" :class="{ met: goal.vitamins?.met }">
          <div class="head"><span class="emo">💊</span><b>Vitamins</b><v-spacer /><button type="button" class="act" @click="open.vitamins = true">{{ data.has_supplements ? 'Edit list' : 'Add mine' }}</button></div>
          <div v-if="data.supplements.length" class="d-flex flex-wrap ga-2 mt-2">
            <button v-for="s in data.supplements" :key="s.id" type="button" class="pill" :class="{ on: s.taken }" :aria-pressed="s.taken" @click="take(s)">
              <v-icon :icon="s.taken ? 'mdi-check-circle' : 'mdi-circle-outline'" size="20" /> <span>{{ s.name }}<small v-if="s.detail"> · {{ s.detail }}</small></span>
            </button>
          </div>
          <div v-else class="sub mt-1">{{ data.has_supplements ? 'Nothing due on this day.' : "Take any tablets? Add them and tick them off. If you don't, skip this." }}</div>
        </div>
      </div>

      <p class="text-body-2 text-medium-emphasis mt-5 mb-2"><v-icon icon="mdi-lock" size="15" /> Just for you. These never count towards goals.</p>
      <div class="tiles">
        <RouterLink class="tile wide flat" to="/body">
          <div class="head">
            <span class="emo">📏</span>
            <div><b>Body measurements</b><div class="sub">{{ data.last_measured ? 'Last: ' + parseYmd(data.last_measured).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : 'Weight, waist, arms and more' }}</div></div>
            <v-spacer /><v-icon icon="mdi-chevron-right" />
          </div>
        </RouterLink>
        <div v-if="data.alcohol" class="tile wide flat">
          <div class="head">
            <span class="emo">🍷</span>
            <div><b>Alcohol</b><div class="sub">{{ data.alcohol.last_7_days }} drink{{ data.alcohol.last_7_days === 1 ? '' : 's' }} in 7 days</div></div>
            <v-spacer />
            <template v-if="data.alcohol.drinks === null">
              <v-btn size="small" variant="tonal" @click="setDrinks(0)">None</v-btn>
              <v-btn size="small" variant="tonal" @click="setDrinks(1)">Add</v-btn>
            </template>
            <template v-else>
              <v-btn icon="mdi-minus" size="small" variant="tonal" :aria-label="data.alcohol.drinks ? 'One less' : 'Clear'" @click="setDrinks(data.alcohol.drinks ? data.alcohol.drinks - 1 : null)" />
              <b class="count" aria-live="polite">{{ data.alcohol.drinks || 'None' }}</b>
              <v-btn icon="mdi-plus" size="small" variant="tonal" aria-label="One more" @click="setDrinks(data.alcohol.drinks + 1)" />
            </template>
          </div>
        </div>
      </div>
    </template>

    <v-dialog v-model="open.move" max-width="480" scrollable>
      <v-card class="pa-5">
        <h2 class="fun-title mb-3">👟 Steps &amp; workouts</h2>
        <div class="d-flex ga-2 align-center">
          <v-text-field v-model="move.steps" type="number" inputmode="numeric" min="0" label="Steps" hide-details />
          <v-btn variant="tonal" height="48" @click="move.steps = (Number(move.steps) || 0) + 1000">+1k</v-btn>
          <v-btn color="secondary" height="48" :loading="busy" :disabled="(Number(move.steps) || 0) === data.activity.steps" @click="saveMove">Save</v-btn>
        </div>
        <v-divider class="my-5" />
        <DayWorkouts :day="day" :today="today" @changed="load(); emit('changed')" />
        <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mt-3">{{ error }}</v-alert>
        <div class="d-flex mt-4"><v-btn variant="text" to="/train">My training</v-btn><v-spacer /><v-btn variant="text" @click="open.move = false">Done</v-btn></div>
      </v-card>
    </v-dialog>

    <v-dialog v-model="open.sleep" max-width="420">
      <v-card class="pa-5 text-center">
        <h2 class="fun-title mb-1">😴 How long did you sleep?</h2>
        <p class="text-body-2 text-medium-emphasis mb-3">The night before {{ day === today ? 'this morning' : weekday + ' morning' }}</p>
        <div class="d-flex align-center justify-center ga-2">
          <v-btn icon="mdi-minus" variant="tonal" aria-label="15 minutes less" @click="sleep = Math.max(15, sleep - 15)" />
          <div class="big" aria-live="polite">{{ hm(sleep) }}</div>
          <v-btn icon="mdi-plus" variant="tonal" aria-label="15 minutes more" @click="sleep = Math.min(960, sleep + 15)" />
        </div>
        <div class="d-flex flex-wrap justify-center ga-2 mt-4">
          <v-chip v-for="h in [5, 6, 7, 8, 9]" :key="h" :color="sleep === h * 60 ? 'primary' : undefined" :variant="sleep === h * 60 ? 'flat' : 'outlined'" @click="sleep = h * 60">{{ h }} h</v-chip>
        </div>
        <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mt-3">{{ error }}</v-alert>
        <div class="d-flex mt-5">
          <v-btn v-if="data?.sleep_minutes" variant="text" @click="saveSleep(0)">Clear</v-btn>
          <v-btn v-else variant="text" @click="open.sleep = false">Cancel</v-btn>
          <v-spacer /><v-btn color="secondary" :loading="busy" @click="saveSleep(sleep)">Save</v-btn>
        </div>
      </v-card>
    </v-dialog>

    <VitaminList v-model="open.vitamins" @changed="load(); emit('changed')" />
    <HabitSettings v-model="open.settings" @changed="load(); emit('changed')" />
  </div>
</template>

<style scoped>
.when { font: 700 16px Nunito, sans-serif; opacity: .7; }
.dots { display: flex; flex-wrap: wrap; gap: 10px; list-style: none; padding: 0; margin: 0 0 14px; }
.dots li { position: relative; width: 44px; height: 44px; border-radius: 50%; display: grid; place-items: center; font-size: 21px; background: rgb(var(--v-theme-surface)); transition: transform .3s cubic-bezier(.3, 1.8, .5, 1); }
.dots .face { filter: grayscale(1); opacity: .55; }
.dots .met { background: #ffb703; transform: scale(1.08); }
.dots .met .face { filter: none; opacity: 1; }
.tick { position: absolute; right: -4px; bottom: -3px; width: 18px; height: 18px; border-radius: 50%; background: rgb(var(--v-theme-success)); color: rgb(var(--v-theme-on-success)); }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
.tiles { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.tile { display: block; text-align: left; padding: 14px; border-radius: 24px; border: 0; color: inherit; text-decoration: none; font: inherit; background: rgb(var(--v-theme-surface)); min-width: 0; overflow-wrap: anywhere; transition: transform .15s; }
button.tile { cursor: pointer; }
button.tile:active, a.tile:active { transform: scale(.97); }
.plus { width: 40px; height: 40px; border-radius: 50%; background: rgba(var(--v-theme-surface), .75); font-size: 24px; flex-shrink: 0; }
.met .plus { background: rgb(var(--v-theme-success)); color: rgb(var(--v-theme-on-success)); }
.go { font-weight: 700; font-size: 14px; }
.tile:focus-visible, .pill:focus-visible, .act:focus-visible { outline: 3px solid #ffb703; outline-offset: 2px; }
.tile.wide { grid-column: 1 / -1; }
.head { display: flex; align-items: center; gap: 8px; min-height: 40px; font-size: 16px; }
.head { overflow-wrap: normal; }
.emo { font-size: 27px; line-height: 1; }
.num { font: 600 27px/1.15 Fredoka, sans-serif; margin-top: 8px; }
.num small { font-size: 14px; font-weight: 500; }
.sub { font-size: 14px; opacity: .85; }
.act { font: 800 14px Nunito, sans-serif; color: inherit; background: rgba(var(--v-theme-surface), .75); border: 0; border-radius: 99px; cursor: pointer; min-height: 40px; padding: 4px 16px; }
.bar { height: 12px; border-radius: 99px; background: rgba(var(--v-theme-surface), .75); overflow: hidden; margin-top: 4px; }
.bar i { display: block; height: 100%; border-radius: 99px; background: rgb(var(--v-theme-secondary)); transition: width .5s; }
.bar i.ok { background: rgb(var(--v-theme-success)); }
.pill { display: inline-flex; align-items: center; gap: 8px; min-height: 44px; padding: 6px 14px; border-radius: 99px; border: 0; background: rgba(var(--v-theme-surface), .75); color: inherit; font: 700 15px Nunito, sans-serif; cursor: pointer; text-align: left; overflow-wrap: anywhere; }
.pill small { font-weight: 400; }
.pill.on { background: rgb(var(--v-theme-success)); color: rgb(var(--v-theme-on-success)); }
.count { min-width: 2.4em; text-align: center; }
.big { font: 700 34px Fredoka, sans-serif; min-width: 5.6em; }
@media (max-width: 400px) {
  .tile:not(.wide) { padding: 12px; }
  .tile:not(.wide) .head { gap: 3px; }
  .tile:not(.wide) .emo { font-size: 21px; }
  .tile:not(.wide) .plus { width: 34px; height: 34px; font-size: 20px; }
}
</style>

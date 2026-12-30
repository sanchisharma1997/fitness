<script setup>
// My training: the week, each day's workouts, my level, and for hardcore people records and load.
import { computed, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { addDays, api, parseYmd } from '../api'
import { loadTraining, time, training } from '../training'
import BigDay from '../components/BigDay.vue'
import DayWorkouts from '../components/DayWorkouts.vue'
import ExerciseGuide from '../components/ExerciseGuide.vue'
import RunTracker from '../components/RunTracker.vue'

const route = useRoute()
const day = ref('')
const week = ref([])
const error = ref('')
const pausing = ref(false)
const busy = ref(false)
const data = computed(() => training.data)
const today = computed(() => data.value?.today)
const LEVELS = [
  { v: 'easy', e: '🌱', t: 'Easy', d: 'Just how long and how it felt. Short and gentle.' },
  { v: 'regular', e: '🏃', t: 'Regular', d: 'Add sets, distance or a note when you want to.' },
  { v: 'hardcore', e: '🔥', t: 'Hardcore', d: 'Full details, personal records and weekly training load.' },
]

loadTraining().then(() => {
  const asked = String(route.query.day || '')
  day.value = /^\d{4}-\d\d-\d\d$/.test(asked) && asked < today.value ? asked : today.value
}).catch((e) => (error.value = e.message))

async function loadWeek() {
  try {
    const asked = day.value
    const r = await api('/me/train/week/' + asked)
    if (asked === day.value) week.value = r.days
  } catch (e) {
    error.value = e.message
  }
}
watch(day, (d) => d && loadWeek())

const last = computed(() => addDays(today.value, data.value.plan_ahead))
function shift(n) {
  const to = addDays(day.value, 7 * n)
  day.value = to > last.value ? last.value : to
}
const fmt = (d, o) => parseYmd(d).toLocaleDateString(undefined, o)
const title = computed(() => (!day.value ? '' : day.value === today.value ? 'Today' : day.value === addDays(today.value, -1) ? 'Yesterday' : fmt(day.value, { weekday: 'long', day: 'numeric', month: 'short' })))
const weekMinutes = computed(() => week.value.reduce((a, d) => a + d.minutes, 0))
const weekLabel = computed(() => (week.value.length ? `${fmt(week.value[0].day, { day: 'numeric', month: 'short' })} – ${fmt(week.value[6].day, { day: 'numeric', month: 'short' })}` : ''))

async function change(path, body) {
  busy.value = true
  error.value = ''
  try {
    await api(path, { method: 'PUT', body })
    await loadTraining()
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
const setLevel = (level) => change('/me/train/settings', { level })
const version = ref(0)
async function pause(on) {
  pausing.value = false
  await change('/me/train/pause', { on })
  version.value++ // the day's list says "paused" too
}
function tracked(day_) {
  day.value = day_
  version.value++
  loadWeek()
}
const maxLoad = computed(() => Math.max(1, ...(data.value?.load?.weeks || [])))
const weekName = (i) => ['4 weeks ago', '3 weeks ago', '2 weeks ago', 'Week before', 'Last 7 days'][i]
</script>

<template>
  <section class="band">
    <v-container class="narrow">
      <h1 class="fun-title">My training</h1>
      <p class="mb-0"><v-icon icon="mdi-lock" size="18" /> Only you can see this, unless you share a workout.</p>
    </v-container>
  </section>

  <v-container class="lift narrow d-grid">
    <v-alert v-if="error" type="error" variant="tonal" rounded="lg" closable class="solid" @click:close="error = ''">{{ error }}</v-alert>

    <template v-if="data && day">
      <v-card v-if="data.paused" class="chunky pa-5" elevation="0">
        <div class="d-flex ga-3">
          <span class="emoji" aria-hidden="true">🩹</span>
          <div>
            <h2 class="fun-title">Take the time you need</h2>
            <p class="mb-2">Your training is paused. Movement isn't one of your goals until you're back, so resting can't cost you your streak.</p>
            <p class="text-body-2 text-medium-emphasis">If it hurts a lot, gets worse or worries you, see a doctor or physio before you start again. Then start easy.</p>
            <v-btn color="secondary" variant="flat" :loading="busy" @click="pause(false)">I'm ready to train again</v-btn>
          </div>
        </div>
      </v-card>
      <v-card v-else-if="data.nudge" class="chunky pa-4 d-flex align-center ga-3" elevation="0">
        <span class="emoji" aria-hidden="true">🧊</span>
        <p class="mb-0" role="status">{{ data.nudge }}</p>
      </v-card>

      <v-card class="chunky pa-5" elevation="0">
        <div class="d-flex align-center mb-2">
          <v-btn icon="mdi-chevron-left" variant="text" size="small" class="ml-n2" aria-label="Week before" @click="shift(-1)" />
          <b>{{ weekLabel }}</b>
          <v-btn icon="mdi-chevron-right" variant="text" size="small" aria-label="Next week" :disabled="!week.length || week[6].day >= last" @click="shift(1)" />
          <v-spacer />
          <span class="text-body-2">{{ weekMinutes ? time(weekMinutes) : 'Nothing yet' }}</span>
        </div>
        <div class="week">
          <button v-for="d in week" :key="d.day" type="button" class="wd" :class="{ on: d.day === day, did: d.minutes, rest: d.rest }" :disabled="d.day > last" :aria-pressed="d.day === day"
            :aria-label="`${fmt(d.day, { weekday: 'long', day: 'numeric', month: 'long' })}: ${d.minutes ? time(d.minutes) : d.rest ? 'rest day' : 'nothing logged'}`" @click="day = d.day">
            <span>{{ fmt(d.day, { weekday: 'narrow' }) }}</span><small>{{ parseYmd(d.day).getDate() }}</small>
            <b>{{ d.minutes ? `${d.minutes}′` : d.rest ? '🛌' : '·' }}</b>
          </button>
        </div>
        <h2 class="fun-title mt-5 mb-3">{{ title }}</h2>
        <DayWorkouts :key="version" :day="day" :today="today" @changed="loadWeek" />
      </v-card>

      <RunTracker @saved="tracked" />

      <ExerciseGuide />

      <BigDay :key="`big-${version}`" />

      <v-card v-if="data.load" class="chunky pa-5" elevation="0">
        <h2 class="fun-title">Training load</h2>
        <p class="text-body-2 text-medium-emphasis">Minutes × how hard it felt, per week. It's here to help you build up slowly. More isn't better, and it never earns points.</p>
        <div v-for="(w, i) in data.load.weeks" :key="i" class="load">
          <span class="text-body-2">{{ weekName(i) }}</span>
          <div class="track"><i :class="{ now: i === 4 }" :style="{ width: (w / maxLoad) * 100 + '%' }" /></div>
          <b>{{ w.toLocaleString() }}</b>
        </div>
        <p v-if="data.load.usual" class="text-body-2 mb-0 mt-3">Your usual week is about <b>{{ data.load.usual.toLocaleString() }}</b>. Try to stay under {{ Math.round(data.load.usual * 1.1).toLocaleString() }} or so next week.</p>
      </v-card>

      <v-card v-if="data.level === 'hardcore'" class="chunky pa-5" elevation="0">
        <h2 class="fun-title mb-2">Personal records</h2>
        <p v-if="!data.records.length" class="text-medium-emphasis mb-0">Add weights or distances to your workouts and your bests show up here.</p>
        <ul v-else class="records">
          <li v-for="r in data.records" :key="r.name"><span><b>{{ r.name }}</b><br><small>{{ fmt(r.day, { day: 'numeric', month: 'short', year: 'numeric' }) }}</small></span><b class="best">{{ r.text }}</b></li>
        </ul>
      </v-card>

      <v-card class="chunky pa-5" elevation="0">
        <h2 class="fun-title mb-3">My level</h2>
        <div class="d-grid levels" role="radiogroup" aria-label="My level">
          <button v-for="l in LEVELS" :key="l.v" type="button" role="radio" class="level" :class="{ on: data.level === l.v }" :aria-checked="data.level === l.v" :disabled="busy || (l.v === 'hardcore' && !data.can_hardcore)" @click="setLevel(l.v)">
            <span class="emoji" aria-hidden="true">{{ l.e }}</span><span><b>{{ l.t }}</b><br><small>{{ l.d }}</small></span>
            <v-icon v-if="data.level === l.v" icon="mdi-check-circle" color="success" />
          </button>
        </div>
        <p v-if="!data.can_hardcore" class="text-body-2 mt-3 mb-0">Hardcore is for adults.<template v-if="!data.knows_age"> Add your age in <RouterLink to="/health/setup">My body &amp; habits</RouterLink> to switch it on.</template></p>
        <p class="text-body-2 text-medium-emphasis mt-3 mb-0">Your level only changes what you see here and how the coach plans. Everyone's goals and badges count the same.</p>
      </v-card>

      <v-btn v-if="!data.paused" variant="text" prepend-icon="mdi-bandage" @click="pausing = true">Injured or unwell? Pause training</v-btn>
    </template>
  </v-container>

  <v-dialog v-model="pausing" max-width="420">
    <v-card class="pa-5">
      <h2 class="fun-title mb-2">Pause training?</h2>
      <p>Movement stops being one of your goals until you're back, so your streak isn't at risk. The coach and reminders stop suggesting workouts.</p>
      <p class="text-body-2 text-medium-emphasis">We only keep the dates, never the reason. Your groups don't see it.</p>
      <div class="d-flex"><v-btn variant="text" @click="pausing = false">Cancel</v-btn><v-spacer /><v-btn color="secondary" variant="flat" @click="pause(true)">Pause</v-btn></div>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.narrow { max-width: 640px; }
.d-grid { display: grid; gap: 18px; grid-template-columns: minmax(0, 1fr); }
.emoji { font-size: 30px; line-height: 1; }
.solid { background-color: rgb(var(--v-theme-surface)); }
.week { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 6px; }
.wd { display: grid; place-items: center; padding: 6px 0; min-height: 68px; border-radius: 14px; border: 2px solid transparent; background: rgb(var(--v-theme-surface-variant)); color: inherit; font: 700 13px Nunito, sans-serif; cursor: pointer; }
.wd small { opacity: .75; font-size: 12px; }
.wd.did { background: rgba(var(--v-theme-success), .3); }
.wd.rest:not(.did) { background: rgba(var(--v-theme-primary), .25); }
.wd.on { border-color: rgb(var(--v-theme-secondary)); }
.wd:disabled { opacity: .4; cursor: default; }
.wd:focus-visible, .level:focus-visible { outline: 3px solid #ffb703; outline-offset: 2px; }
.load { display: grid; grid-template-columns: 6.6em minmax(0, 1fr) 3.4em; gap: 10px; align-items: center; margin-top: 8px; }
.load b { text-align: right; }
.track { height: 14px; border-radius: 99px; background: rgb(var(--v-theme-surface-variant)); overflow: hidden; }
.track i { display: block; height: 100%; border-radius: 99px; background: rgba(var(--v-theme-primary), .55); transition: width .4s; }
.track i.now { background: rgb(var(--v-theme-secondary)); }
.records { list-style: none; padding: 0; margin: 0; }
.records li { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 8px 0; border-bottom: 1px solid rgba(var(--v-theme-on-surface), .1); overflow-wrap: anywhere; }
.records li:last-child { border: 0; }
.records small { opacity: .75; }
.best { font: 700 18px Fredoka, sans-serif; text-align: right; }
.levels { gap: 10px; }
.level { display: grid; grid-template-columns: auto minmax(0, 1fr) auto; gap: 12px; align-items: center; text-align: left; padding: 12px 14px; border-radius: 16px; border: 2px solid rgba(var(--v-theme-primary), .3); background: transparent; color: inherit; font: 16px/1.35 Nunito, sans-serif; cursor: pointer; }
.level small { font-size: 14px; opacity: .8; }
.level.on { border-color: rgb(var(--v-theme-success)); background: rgba(var(--v-theme-success), .14); }
.level:disabled:not(.on) { opacity: .55; cursor: default; }
</style>

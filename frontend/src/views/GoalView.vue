<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { chime } from '../fun'

const props = defineProps({ id: [String, Number] })
const router = useRouter()
const g = ref(null)
const error = ref('')
const day = ref(null)
const saved = ref(false)
const openNote = ref(null)
let saveTimer = null

async function load(d) {
  const q = d ? `?day=${d}` : ''
  g.value = await api(`/me/goals/${props.id}${q}`)
  day.value = g.value.day
}
onMounted(() => load().catch((e) => (error.value = e.message)))

const isToday = computed(() => g.value && day.value === g.value.today)
const canBack = computed(() => g.value && day.value > g.value.started_on)
function shift(n) {
  const d = new Date(day.value + 'T12:00')
  d.setDate(d.getDate() + n)
  load(d.toISOString().slice(0, 10))
}
const dayLabel = computed(() => {
  if (!g.value) return ''
  if (isToday.value) return 'Today'
  return new Date(day.value + 'T12:00').toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'short' })
})

const doneCount = computed(() => g.value?.tasks.filter((t) => t.done || t.auto_done).length || 0)
const allDone = computed(() => g.value && g.value.tasks.length && doneCount.value === g.value.tasks.length)

function save() {
  clearTimeout(saveTimer)
  saveTimer = setTimeout(async () => {
    const checks = Object.fromEntries(g.value.tasks.map((t) => [t.key, { done: t.done, note: t.note || '' }]))
    try {
      await api(`/me/goals/${props.id}/day/${day.value}`, {
        method: 'PUT',
        body: { checks, note: g.value.note || null, weight_kg: g.value.weight_kg ? Number(g.value.weight_kg) : null },
      })
      saved.value = true
      setTimeout(() => (saved.value = false), 1500)
      const h = g.value.history.find((x) => x.day === day.value)
      if (h) h.done = doneCount.value
    } catch (e) {
      error.value = e.message
    }
  }, 500)
}
function toggle(t) {
  if (t.auto_done) return
  t.done = !t.done
  if (t.done) chime()
  save()
}
watch(allDone, (v, old) => v && old === false && isToday.value && chime())

// ---------- 75 Hard ----------
const missedFirst = computed(() => g.value?.missed?.[0])
async function restart() {
  await api(`/me/goals/${props.id}/restart`, { method: 'POST' })
  await load()
}
const finished75 = computed(() => g.value?.program === '75hard' && g.value.day_number > 75 && !g.value.missed.length)

// ---------- history squares ----------
const squares = computed(() => {
  if (!g.value) return []
  const h = g.value.history
  if (g.value.program === '75hard') {
    const run = h.filter((x) => x.day >= g.value.run_start)
    return Array.from({ length: 75 }, (_, i) => run[i] || null)
  }
  return h.slice(-35)
})
function sqClass(s) {
  if (!s) return 'future'
  if (!s.total) return 'none'
  if (s.done === s.total) return 'full'
  if (s.done > 0) return 'part'
  return 'none'
}
const streak = computed(() => {
  if (!g.value) return 0
  let n = 0
  const h = [...g.value.history].reverse()
  for (const [i, x] of h.entries()) {
    if (x.total && x.done === x.total) n++
    else if (i === 0) continue // today isn't over yet
    else break
  }
  return n
})

// ---------- pregnancy & cycle ----------
const info = computed(() => g.value?.status_info || {})
const fmt = (d) => new Date(d + 'T12:00').toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
const editCycle = ref(false)
const cycleForm = ref({ last_period: '', cycle_days: 28 })
function openCycle() {
  cycleForm.value = { last_period: g.value.settings.last_period || '', cycle_days: g.value.settings.cycle_days || 28 }
  editCycle.value = true
}
async function saveCycle() {
  try {
    await api(`/me/goals/${props.id}`, { method: 'PATCH', body: { settings: { last_period: cycleForm.value.last_period || null, cycle_days: Number(cycleForm.value.cycle_days) || 28 } } })
    editCycle.value = false
    await load(day.value)
  } catch (e) {
    error.value = e.message
  }
}
const weightTrend = computed(() => {
  const w = g.value?.weights || []
  if (w.length < 2) return null
  return (w.at(-1).kg - w[0].kg).toFixed(1)
})

// ---------- ask the coach ----------
const question = ref('')
const answer = ref('')
const asking = ref(false)
const ideas = computed(() => ({
  pregnancy: ['What should I eat this week?', 'Is it safe to walk every day?', 'Tips for back pain?'],
  ttc_female: ['What foods help fertility?', 'How do I know I am ovulating?'],
  ttc_male: ['Which foods help sperm health?', 'Is cycling okay?'],
  '75hard': ['Ideas for an outdoor workout in winter?', 'How do I drink a gallon without struggling?'],
}[g.value?.program] || ['How can I stay motivated?', 'What should I eat after a workout?']))
async function ask() {
  asking.value = true
  answer.value = ''
  try {
    answer.value = (await api(`/me/goals/${props.id}/ask`, { method: 'POST', body: { question: question.value } })).answer
  } catch (e) {
    error.value = e.message
  } finally {
    asking.value = false
  }
}

// ---------- finish / stop ----------
const confirmDelete = ref(false)
async function setStatus(status) {
  await api(`/me/goals/${props.id}`, { method: 'PATCH', body: { status } })
  if (status === 'done') chime()
  router.push('/goals')
}
async function remove() {
  await api(`/me/goals/${props.id}`, { method: 'DELETE' })
  router.push('/goals')
}
const AUTO_HINT = { water: 'Ticked from your water glasses', water15: 'Ticked: 15 glasses logged', steps: 'Ticked from your steps', move45: 'Ticked from your workout minutes' }
</script>

<template>
  <section class="band">
    <v-container class="narrow">
      <v-btn variant="text" prepend-icon="mdi-arrow-left" class="px-0 mb-1" to="/goals" color="white">My goals</v-btn>
      <h1 v-if="g" class="fun-title">{{ g.emoji }} {{ g.title }}</h1>
      <p v-if="g" class="mb-0"><v-icon icon="mdi-lock" size="16" /> Only you can see this</p>
    </v-container>
  </section>

  <v-container v-if="g" class="lift narrow d-grid">
    <v-alert v-if="error" type="error" variant="tonal" rounded="lg" closable @click:close="error = ''">{{ error }}</v-alert>
    <v-alert v-if="g.group_id" type="info" variant="tonal" rounded="lg" icon="mdi-trophy" density="compact">
      Part of a group challenge. Your group sees your day, ticks and streak, never your notes.
      <v-btn :to="'/groups/' + g.group_id" size="small" variant="text" class="ml-1">See the board</v-btn>
    </v-alert>

    <!-- pregnancy -->
    <v-card v-if="g.program === 'pregnancy' && info.week !== undefined" class="chunky pa-4 preg" elevation="0">
      <div class="d-flex align-center ga-3">
        <div class="big">🤰</div>
        <div class="flex-grow-1">
          <div class="fun-title text-h5">Week {{ info.week }}<span class="text-body-1"> + {{ info.day }} days</span></div>
          <div class="text-body-2">Trimester {{ info.trimester }} · {{ info.days_to_go }} days to go</div>
        </div>
      </div>
      <v-progress-linear :model-value="info.progress" color="secondary" height="12" rounded class="my-3" />
      <p v-if="info.baby_size" class="mb-1">Your baby is about the size of <b>{{ info.baby_size }}</b> 💛</p>
      <p class="text-caption mb-0">Due around {{ new Date(info.due_date + 'T12:00').toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' }) }}</p>
    </v-card>

    <!-- cycle -->
    <v-card v-if="g.program === 'ttc_female'" class="chunky pa-4" elevation="0">
      <template v-if="info.cycle_day">
        <div class="d-flex align-center ga-3">
          <div class="big">{{ info.fertile_now ? '🌸' : '🗓️' }}</div>
          <div class="flex-grow-1">
            <div class="fun-title text-h6">{{ info.fertile_now ? 'Your fertile days are now' : `Cycle day ${info.cycle_day}` }}</div>
            <div class="text-body-2">Fertile window: {{ fmt(info.fertile_from) }} – {{ fmt(info.fertile_to) }} · ovulation around {{ fmt(info.ovulation) }}</div>
            <div class="text-body-2">Next period around {{ fmt(info.next_period) }}</div>
          </div>
        </div>
        <p class="text-caption text-medium-emphasis mt-2 mb-0">Estimates from a {{ info.cycle_days }}-day cycle. Bodies vary!</p>
      </template>
      <p v-else class="mb-0">Add your last period to see your fertile days.</p>
      <v-btn variant="tonal" size="small" class="mt-2" prepend-icon="mdi-pencil" @click="openCycle">{{ info.cycle_day ? 'My period started' : 'Add my cycle' }}</v-btn>
    </v-card>

    <!-- 75 hard: missed a day -->
    <v-alert v-if="g.program === '75hard' && missedFirst" type="warning" variant="tonal" rounded="lg" icon="mdi-restart">
      <b>Oops, {{ fmt(missedFirst) }} wasn't complete.</b> 75 Hard rules say you start again from Day 1. You can still tick it off if you just forgot to log it.
      <div class="mt-2"><v-btn color="warning" size="small" @click="restart">Start again from today</v-btn></div>
    </v-alert>
    <v-alert v-if="finished75" type="success" variant="tonal" rounded="lg" icon="mdi-trophy">
      <b>You did 75 Hard! 🏆</b> That's huge.
      <div class="mt-2"><v-btn color="success" size="small" @click="setStatus('done')">Mark it complete</v-btn></div>
    </v-alert>

    <!-- checklist -->
    <v-card class="chunky pa-4" elevation="0">
      <div class="d-flex align-center mb-1">
        <v-btn icon="mdi-chevron-left" variant="text" size="small" :disabled="!canBack" aria-label="Day before" @click="shift(-1)" />
        <div class="flex-grow-1 text-center">
          <div class="fun-title text-h6">{{ dayLabel }}</div>
          <div class="text-caption">{{ g.length ? `Day ${Math.floor((new Date(day) - new Date(g.run_start)) / 864e5) + 1} of ${g.length}` : `Day ${Math.floor((new Date(day) - new Date(g.started_on)) / 864e5) + 1}` }}</div>
        </div>
        <v-btn icon="mdi-chevron-right" variant="text" size="small" :disabled="isToday" aria-label="Next day" @click="shift(1)" />
      </div>
      <v-progress-linear :model-value="g.tasks.length ? (doneCount / g.tasks.length) * 100 : 0" :color="allDone ? 'success' : 'secondary'" height="10" rounded class="mb-3" />
      <div v-if="allDone" class="text-center mb-2 fun-title text-success">All done for {{ isToday ? 'today' : 'this day' }}! 🎉</div>

      <div v-for="t in g.tasks" :key="t.key" class="task" :class="{ on: t.done || t.auto_done }">
        <div class="d-flex align-start ga-2">
          <button class="box" :aria-pressed="t.done || t.auto_done" :aria-label="t.label" :disabled="t.auto_done" @click="toggle(t)">
            <v-icon v-if="t.done || t.auto_done" icon="mdi-check-bold" size="20" />
          </button>
          <div class="flex-grow-1" style="min-width: 0" @click="toggle(t)">
            <div class="label">{{ t.label }}</div>
            <div v-if="t.auto_done" class="text-caption text-success">{{ AUTO_HINT[t.auto] }}</div>
            <div v-else-if="t.hint" class="text-caption text-medium-emphasis">{{ t.hint }}</div>
            <div v-if="t.note && openNote !== t.key" class="text-caption note">📝 {{ t.note }}</div>
          </div>
          <v-btn icon="mdi-note-edit-outline" size="small" variant="text" :aria-label="`What I did for ${t.label}`" @click="openNote = openNote === t.key ? null : t.key" />
        </div>
        <v-text-field v-if="openNote === t.key" v-model="t.note" density="compact" hide-details autofocus maxlength="200" placeholder="What did you do? e.g. 5 km run in the park" class="mt-1 ml-10" @update:model-value="save" @keydown.enter="openNote = null" />
      </div>

      <v-text-field v-if="g.program === 'pregnancy'" v-model="g.weight_kg" type="number" label="My weight today (optional)" suffix="kg" class="mt-3" hide-details @update:model-value="save" />
      <v-textarea v-model="g.note" label="How did it go? (optional)" rows="2" auto-grow class="mt-3" hide-details maxlength="1000" @update:model-value="save" />
      <div class="text-caption text-right mt-1" style="min-height: 18px">{{ saved ? 'Saved ✓' : '' }}</div>
    </v-card>

    <!-- progress -->
    <v-card class="chunky pa-4" elevation="0">
      <div class="d-flex align-center mb-2">
        <div class="fun-title text-h6 flex-grow-1">{{ g.program === '75hard' ? 'Your 75 days' : 'Your progress' }}</div>
        <v-chip v-if="streak" color="secondary" size="small">🔥 {{ streak }} day streak</v-chip>
      </div>
      <div class="squares" :class="{ hard: g.program === '75hard' }">
        <div v-for="(s, i) in squares" :key="i" class="sq" :class="sqClass(s)" :title="s ? `${s.day}: ${s.done}/${s.total}` : ''">
          <span v-if="g.program === '75hard'">{{ i + 1 }}</span>
        </div>
      </div>
      <div class="d-flex ga-3 text-caption mt-2">
        <span><i class="dot full" /> all done</span><span><i class="dot part" /> some</span><span><i class="dot none" /> none</span>
      </div>
      <p v-if="g.program === 'pregnancy' && g.weights.length" class="text-body-2 mt-3 mb-0">
        Weight: {{ g.weights.at(-1).kg }} kg<span v-if="weightTrend"> ({{ weightTrend > 0 ? '+' : '' }}{{ weightTrend }} kg since {{ fmt(g.weights[0].day) }})</span>. Steady gain is normal. Your doctor will tell you what's right for you.
      </p>
    </v-card>

    <!-- guide -->
    <div v-if="g.guide.length">
      <h2 class="fun-title mb-2">Guide</h2>
      <v-expansion-panels variant="accordion" class="chunky-panels">
        <v-expansion-panel v-for="(sec, i) in g.guide" :key="i" :title="sec.title" rounded="lg">
          <v-expansion-panel-text>
            <ul class="pl-4"><li v-for="(p, j) in sec.points" :key="j" class="mb-1">{{ p }}</li></ul>
          </v-expansion-panel-text>
        </v-expansion-panel>
      </v-expansion-panels>
      <p v-if="['pregnancy', 'ttc_female', 'ttc_male'].includes(g.program)" class="text-caption text-medium-emphasis mt-2">General guidance from public health sources, not medical advice. Always follow your own doctor.</p>
    </div>

    <!-- ask -->
    <v-card v-if="g.coach_on" class="chunky pa-4" elevation="0">
      <div class="fun-title text-h6 mb-1">Ask the coach 💬</div>
      <p class="text-caption text-medium-emphasis">Private: just between you and the coach.</p>
      <div class="d-flex flex-wrap ga-1 mb-2">
        <v-chip v-for="q in ideas" :key="q" size="small" variant="outlined" @click="question = q">{{ q }}</v-chip>
      </div>
      <v-textarea v-model="question" rows="2" auto-grow hide-details maxlength="500" placeholder="Type your question…" />
      <v-btn color="primary" class="mt-2" :loading="asking" :disabled="question.trim().length < 3" prepend-icon="mdi-send" @click="ask">Ask</v-btn>
      <div v-if="answer" class="answer mt-3 pa-3">{{ answer }}</div>
    </v-card>

    <div class="d-flex flex-wrap ga-2 justify-center mb-6">
      <v-btn v-if="g.status === 'active'" variant="tonal" color="success" prepend-icon="mdi-flag-checkered" @click="setStatus('done')">I reached it!</v-btn>
      <v-btn v-if="g.status === 'active'" variant="text" prepend-icon="mdi-pause" @click="setStatus('stopped')">Stop this goal</v-btn>
      <v-btn v-else variant="tonal" prepend-icon="mdi-play" @click="setStatus('active')">Start it again</v-btn>
      <v-btn variant="text" color="error" prepend-icon="mdi-delete" @click="confirmDelete = true">Delete</v-btn>
    </div>
  </v-container>

  <v-dialog v-model="editCycle" max-width="420">
    <v-card class="pa-5">
      <div class="fun-title text-h6 mb-3">My cycle</div>
      <v-text-field v-model="cycleForm.last_period" type="date" :max="g?.today" label="First day of my last period" />
      <v-text-field v-model="cycleForm.cycle_days" type="number" label="My cycle is usually" suffix="days" />
      <div class="d-flex"><v-btn variant="text" @click="editCycle = false">Cancel</v-btn><v-spacer /><v-btn color="secondary" @click="saveCycle">Save</v-btn></div>
    </v-card>
  </v-dialog>

  <v-dialog v-model="confirmDelete" max-width="400">
    <v-card class="pa-5">
      <div class="fun-title text-h6 mb-2">Delete this goal?</div>
      <p>All its ticks and notes will be gone for good.</p>
      <div class="d-flex"><v-btn variant="text" @click="confirmDelete = false">Keep it</v-btn><v-spacer /><v-btn color="error" @click="remove">Delete</v-btn></div>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.narrow { max-width: 640px; }
.d-grid { display: grid; gap: 18px; grid-template-columns: minmax(0, 1fr); }
.big { font-size: 40px; line-height: 1; }
.preg { background: linear-gradient(135deg, #fff4f8, #fff8e6); }
.task { padding: 10px 0; border-bottom: 1px dashed rgba(var(--v-theme-primary), .2); cursor: pointer; }
.task:last-of-type { border-bottom: 0; }
.box { width: 30px; height: 30px; flex-shrink: 0; border-radius: 10px; border: 3px solid rgb(var(--v-theme-secondary)); display: grid; place-items: center; color: #fff; transition: transform .12s, background .12s; }
.box:active { transform: scale(.88); }
.on .box { background: rgb(var(--v-theme-secondary)); }
.on .box:disabled { background: rgb(var(--v-theme-success)); border-color: rgb(var(--v-theme-success)); }
.label { font-weight: 700; line-height: 1.3; }
.on .label { text-decoration: line-through; text-decoration-color: rgba(0, 0, 0, .35); }
.note { color: rgb(var(--v-theme-primary)); }
.squares { display: grid; grid-template-columns: repeat(7, 1fr); gap: 5px; }
.squares.hard { grid-template-columns: repeat(10, 1fr); }
.sq { aspect-ratio: 1; border-radius: 6px; display: grid; place-items: center; font-size: 10px; font-weight: 700; color: rgba(0, 0, 0, .45); }
.sq.full { background: rgb(var(--v-theme-success)); color: #fff; }
.sq.part { background: #ffd166; }
.sq.none { background: rgba(var(--v-theme-primary), .12); }
.sq.future { background: transparent; border: 2px dashed rgba(var(--v-theme-primary), .2); }
.dot { display: inline-block; width: 10px; height: 10px; border-radius: 3px; vertical-align: middle; }
.dot.full { background: rgb(var(--v-theme-success)); }
.dot.part { background: #ffd166; }
.dot.none { background: rgba(var(--v-theme-primary), .2); }
.answer { white-space: pre-wrap; background: rgba(var(--v-theme-primary), .07); border-radius: 14px; }
</style>

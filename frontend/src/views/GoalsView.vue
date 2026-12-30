<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { todayYmd } from '../clock'
import { chime } from '../fun'

const router = useRouter()
const data = ref(null)
const error = ref('')

async function load() {
  data.value = await api('/me/goals')
}
onMounted(() => load().catch((e) => (error.value = e.message)))

const TINTS = ['peach', 'rose', 'sky', 'grape', 'mint', 'sun']
const FOR_LABEL = { female: 'For women', male: 'For men' }
const choices = computed(() => {
  if (!data.value) return []
  const sex = data.value.sex
  const activeKeys = new Set(data.value.active.map((g) => g.program))
  return data.value.programs
    .filter((p) => p.for === 'any' || !sex || p.for === sex)
    .map((p) => ({ ...p, running: p.key !== 'custom' && activeKeys.has(p.key) }))
})

// ---------- starting a goal ----------
const picking = ref(null) // the program being started
const askSex = ref(false)
const busy = ref(false)
const form = ref({})
const customGoal = ref('')
const customTasks = ref([])
const customTitle = ref('')
const making = ref(false)
const pregMode = ref('lmp')
const today = todayYmd()

function pick(p) {
  if (p.running) return
  error.value = ''
  if (p.for !== 'any' && !data.value.sex) {
    picking.value = p
    askSex.value = true
    return
  }
  open(p)
}
function open(p) {
  picking.value = p
  form.value = { lmp: '', due_date: '', last_period: '', cycle_days: 28 }
  customGoal.value = ''
  customTasks.value = []
  customTitle.value = ''
}

async function setSex(sex) {
  // Save it to the private profile, keeping everything else as it is
  const { profile } = await api('/me/health')
  const keep = profile ? { ...profile } : {}
  delete keep.bmi
  delete keep.guide
  await api('/me/health', { method: 'PUT', body: { ...keep, sex } })
  data.value.sex = sex
  askSex.value = false
  if (picking.value.for === sex) open(picking.value)
  else picking.value = null
}

async function makeChecklist() {
  making.value = true
  error.value = ''
  try {
    const r = await api('/me/goals/suggest', { method: 'POST', body: { goal: customGoal.value } })
    customTitle.value = r.title
    customTasks.value = r.tasks
  } catch (e) {
    error.value = e.message
  } finally {
    making.value = false
  }
}

async function start() {
  busy.value = true
  error.value = ''
  const p = picking.value
  const settings = {}
  if (p.key === 'pregnancy') {
    if (pregMode.value === 'lmp') settings.lmp = form.value.lmp || null
    else settings.due_date = form.value.due_date || null
  }
  if (p.key === 'ttc_female' && form.value.last_period) {
    settings.last_period = form.value.last_period
    settings.cycle_days = Number(form.value.cycle_days) || 28
  }
  if (p.key === 'custom') {
    settings.title = customTitle.value || 'My own goal'
    settings.tasks = customTasks.value.filter((t) => t.label.trim())
  }
  try {
    const g = await api('/me/goals', { method: 'POST', body: { program: p.key, settings } })
    chime()
    picking.value = null
    router.push('/goals/' + g.id)
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

function subline(g) {
  if (g.program === 'pregnancy' && g.info.week !== undefined) return `Week ${g.info.week}${g.info.baby_size ? ` · baby is about the size of ${g.info.baby_size}` : ''}`
  if (g.program === 'ttc_female' && g.info.cycle_day) return g.info.fertile_now ? 'Fertile days now 🌸' : `Cycle day ${g.info.cycle_day} · next period ~${fmt(g.info.next_period)}`
  return g.length ? `Day ${g.day_number} of ${g.length}` : `Day ${g.day_number}`
}
const fmt = (d) => new Date(d + 'T12:00').toLocaleDateString(undefined, { day: 'numeric', month: 'short' })
</script>

<template>
  <section class="band">
    <v-container class="narrow">
      <h1 class="fun-title">My goals</h1>
      <p class="mb-0"><v-icon icon="mdi-lock" size="16" /> Only you can see your goals</p>
    </v-container>
  </section>

  <v-container v-if="data" class="lift narrow d-grid">
    <v-alert v-if="error && !picking" type="error" variant="tonal" rounded="lg" closable @click:close="error = ''">{{ error }}</v-alert>

    <v-card v-for="g in data.active" :key="g.id" class="chunky pa-4" elevation="0" :to="'/goals/' + g.id">
      <div class="d-flex align-center ga-3">
        <div class="emoji">{{ g.emoji }}</div>
        <div class="flex-grow-1" style="min-width: 0">
          <div class="fun-title text-h6 text-truncate">{{ g.title }}</div>
          <div class="text-body-2 text-medium-emphasis">{{ subline(g) }}</div>
        </div>
        <v-progress-circular :model-value="g.today_total ? (g.today_done / g.today_total) * 100 : 0" :color="g.today_done === g.today_total ? 'success' : 'secondary'" size="54" width="6">
          <b>{{ g.today_done }}/{{ g.today_total }}</b>
        </v-progress-circular>
      </div>
    </v-card>

    <div>
      <h2 class="fun-title mb-2" :class="{ first: !data.active.length }">{{ data.active.length ? 'Start another goal' : 'Pick a goal' }}</h2>
      <div class="grid">
        <button v-for="(p, i) in choices" :key="p.key" class="pick" :class="[TINTS[i % TINTS.length], { running: p.running }]" @click="pick(p)">
          <div class="emoji">{{ p.emoji }}</div>
          <div class="fun-title t">{{ p.title }}</div>
          <div class="text-caption b">{{ p.blurb }}</div>
          <v-chip v-if="p.running" size="x-small" color="success" class="mt-1">Going now</v-chip>
          <v-chip v-else-if="FOR_LABEL[p.for] && !data.sex" size="x-small" variant="tonal" class="mt-1">{{ FOR_LABEL[p.for] }}</v-chip>
        </button>
      </div>
    </div>

    <div v-if="data.past.length">
      <h2 class="fun-title mb-2 text-h6">Earlier goals</h2>
      <v-list class="bg-transparent pa-0">
        <v-list-item v-for="g in data.past" :key="g.id" :to="'/goals/' + g.id" rounded="lg" :title="`${g.emoji} ${g.title}`" :subtitle="g.status === 'done' ? 'Completed 🎉' : 'Stopped'" />
      </v-list>
    </div>
  </v-container>

  <!-- which describes you? -->
  <v-dialog v-model="askSex" max-width="420">
    <v-card class="pa-5">
      <div class="fun-title text-h6 mb-1">Which describes you?</div>
      <p class="text-body-2 text-medium-emphasis">So we can show the goals made for you. It stays private in your profile.</p>
      <div class="d-flex ga-2">
        <v-btn color="secondary" class="flex-grow-1" size="large" @click="setSex('female')">Female</v-btn>
        <v-btn color="primary" class="flex-grow-1" size="large" @click="setSex('male')">Male</v-btn>
      </div>
    </v-card>
  </v-dialog>

  <!-- start a goal -->
  <v-dialog :model-value="!!picking && !askSex" max-width="520" scrollable @update:model-value="(v) => !v && (picking = null)">
    <v-card v-if="picking" class="pa-5">
      <div class="d-flex align-center ga-2 mb-1">
        <span class="emoji">{{ picking.emoji }}</span>
        <div class="fun-title text-h5">{{ picking.title }}</div>
      </div>
      <p class="text-body-2 mb-4">{{ picking.blurb }}</p>

      <template v-if="picking.key === 'pregnancy'">
        <v-btn-toggle v-model="pregMode" mandatory density="compact" rounded="pill" color="secondary" variant="outlined" class="mb-3">
          <v-btn value="lmp" size="small">Last period</v-btn>
          <v-btn value="due" size="small">Due date</v-btn>
        </v-btn-toggle>
        <v-text-field v-if="pregMode === 'lmp'" v-model="form.lmp" type="date" :max="today" label="First day of my last period" />
        <v-text-field v-else v-model="form.due_date" type="date" label="Due date my doctor gave" />
      </template>

      <template v-if="picking.key === 'ttc_female'">
        <p class="text-body-2 font-weight-bold mb-2">For your cycle tracker (optional)</p>
        <v-text-field v-model="form.last_period" type="date" :max="today" label="First day of my last period" />
        <v-text-field v-model="form.cycle_days" type="number" label="My cycle is usually" suffix="days" hint="Most cycles are 21–35 days. 28 if you're not sure." persistent-hint />
      </template>

      <template v-if="picking.key === 'custom'">
        <v-textarea v-model="customGoal" label="What's your goal?" placeholder="e.g. Run 5 km by March, sleep better, stop eating junk after 8 pm" rows="2" auto-grow maxlength="300" />
        <v-btn v-if="data.coach_on" block color="primary" variant="tonal" prepend-icon="mdi-auto-fix" :loading="making" :disabled="customGoal.trim().length < 3" class="mb-3" @click="makeChecklist">Make my checklist</v-btn>
        <template v-if="customTasks.length || !data.coach_on">
          <v-text-field v-model="customTitle" label="Goal name" maxlength="80" />
          <p class="text-body-2 font-weight-bold mb-2">Every day I will…</p>
          <div v-for="(t, i) in customTasks" :key="i" class="d-flex ga-1 align-center mb-1">
            <v-text-field v-model="t.label" density="compact" hide-details maxlength="120" />
            <v-btn icon="mdi-close" size="small" variant="text" :aria-label="`Remove ${t.label}`" @click="customTasks.splice(i, 1)" />
          </div>
          <v-btn v-if="customTasks.length < 12" variant="text" prepend-icon="mdi-plus" @click="customTasks.push({ label: '', hint: '' })">Add a task</v-btn>
        </template>
      </template>

      <template v-if="!['custom'].includes(picking.key)">
        <p class="text-caption text-medium-emphasis mb-2">You'll tick these every day, and add a note for what you did.</p>
      </template>

      <v-alert v-if="error" type="error" variant="tonal" rounded="lg" density="compact" class="mb-3">{{ error }}</v-alert>
      <p v-if="['pregnancy', 'ttc_female', 'ttc_male'].includes(picking.key)" class="text-caption text-medium-emphasis">General guidance only, not medical advice. Your doctor knows you best.</p>
      <div class="d-flex ga-2 mt-2">
        <v-btn variant="text" @click="picking = null">Cancel</v-btn>
        <v-spacer />
        <v-btn color="secondary" size="large" prepend-icon="mdi-flag-checkered" :loading="busy" :disabled="picking.key === 'custom' && !customTasks.some((t) => t.label.trim())" @click="start">Start</v-btn>
      </div>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.narrow { max-width: 640px; }
.d-grid { display: grid; gap: 18px; grid-template-columns: minmax(0, 1fr); }
.emoji { font-size: 38px; line-height: 1; }
.first { margin-top: 44px; }
.pick:focus-visible { outline: 3px solid #ffb703; outline-offset: 2px; }
.grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
.pick { text-align: left; padding: 14px; border-radius: 24px; border: 0; font: inherit; cursor: pointer; transition: transform .12s; }
.pick:active { transform: scale(.97); }
.pick.running { opacity: .6; cursor: default; }
.pick .t { font-size: 17px; margin: 6px 0 4px; }
.pick .b { opacity: .9; line-height: 1.3; display: -webkit-box; -webkit-line-clamp: 3; -webkit-box-orient: vertical; overflow: hidden; }
</style>

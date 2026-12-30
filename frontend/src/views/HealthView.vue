<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api, addDays, parseYmd } from '../api'
import { chime } from '../fun'
import { hourNow } from '../clock'
import { shrink } from '../photo'
import { inApp } from '../phone'
import BarcodeScanner from '../components/BarcodeScanner.vue'
import DayWorkouts from '../components/DayWorkouts.vue'

const route = useRoute()
const today = ref('')
const day = ref('')
const profile = ref(null)
const claudeOn = ref(false)
const data = ref(null)
const week = ref([])
const error = ref('')
const myPlan = ref(null)
const myGroups = ref([])
const shareOffer = ref(null) // { dataUrl, caption } after saving a photo meal
const sharedTo = ref([])

const MEALS = [
  { v: 'breakfast', t: 'Breakfast', i: 'mdi-coffee' },
  { v: 'lunch', t: 'Lunch', i: 'mdi-food' },
  { v: 'snack', t: 'Snack', i: 'mdi-food-apple' },
  { v: 'dinner', t: 'Dinner', i: 'mdi-food-turkey' },
]

function guessMeal() {
  const h = hourNow()
  return h < 11 ? 'breakfast' : h < 15 ? 'lunch' : h < 19 ? 'snack' : 'dinner'
}

onMounted(async () => {
  try {
    const h = await api('/me/health')
    profile.value = h.profile
    claudeOn.value = h.claude_counter
    today.value = h.today
    const asked = String(route.query.day || '') // the Today page links to the day you were on
    day.value = /^\d{4}-\d\d-\d\d$/.test(asked) && asked < h.today ? asked : h.today
    myPlan.value = await api('/me/plan').catch(() => null)
    myGroups.value = (await api('/me').catch(() => ({ groups: [] }))).groups
  } catch (e) {
    error.value = e.message
  }
})

async function loadDay() {
  if (!day.value) return
  const [d, w, t] = await Promise.all([api('/me/health/day/' + day.value), api('/me/health/week?end=' + day.value), api('/me/track/' + day.value)])
  aims.value = t.targets
  data.value = d
  week.value = w.days
  steps.value = d.activity.steps || null
}
watch(day, () => loadDay().catch((e) => (error.value = e.message)))

const dayLabel = computed(() => {
  if (!day.value) return ''
  if (day.value === today.value) return 'Today'
  if (day.value === addDays(today.value, -1)) return 'Yesterday'
  return parseYmd(day.value).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'short' })
})

// ---------- goals ----------
const aims = ref({}) // the person's own protein and fibre targets
const guide = computed(() => profile.value?.guide)
const stepGoal = computed(() => profile.value?.step_goal || 8000)
const pct = (v, g) => (g ? Math.min(100, Math.round((v / g) * 100)) : 0)
const ring = computed(() => {
  const t = data.value?.totals || {}
  const g = guide.value || {}
  return [
    { k: 'Calories', v: Math.round(t.calories || 0), g: g.calories, unit: 'kcal', color: 'secondary' },
    { k: 'Protein', v: Math.round(t.protein_g || 0), g: aims.value.protein, unit: 'g', color: 'primary' },
    { k: 'Fibre', v: Math.round(t.fiber_g || 0), g: aims.value.fiber, unit: 'g', color: 'success' },
  ]
})

// ---------- food: type or speak ----------
const text = ref('')
const meal = ref(guessMeal())
const counting = ref(false)
const preview = ref(null)
const saving = ref(false)

const Speech = !inApp && (window.SpeechRecognition || window.webkitSpeechRecognition) // the phone app has no microphone access: the keyboard's own dictation works
const canSpeak = !!Speech && window.isSecureContext
const listening = ref(false)
let rec = null

function toggleMic() {
  if (listening.value) return rec?.stop()
  rec = new Speech()
  rec.lang = navigator.language?.startsWith('hi') ? 'hi-IN' : 'en-IN'
  rec.interimResults = true
  rec.continuous = false
  const before = text.value ? text.value.trim() + ', ' : ''
  rec.onresult = (ev) => {
    text.value = before + Array.from(ev.results).map((r) => r[0].transcript).join(' ')
  }
  rec.onerror = (ev) => {
    if (ev.error === 'not-allowed') error.value = 'Allow the microphone for this site to speak your meals.'
  }
  rec.onend = () => (listening.value = false)
  listening.value = true
  rec.start()
}
onBeforeUnmount(() => rec?.abort())

async function countIt() {
  error.value = ''
  counting.value = true
  try {
    preview.value = await api('/me/food/count', { method: 'POST', body: { text: text.value } })
  } catch (e) {
    error.value = e.message
  } finally {
    counting.value = false
  }
}

function dropItem(i) {
  preview.value.items.splice(i, 1)
  if (preview.value.counted_by === 'barcode') text.value = preview.value.items.map((i) => `${i.name}, ${i.amount}`).join('; ').slice(0, 500)
  if (!preview.value.items.length) preview.value = null
}
// ---------- food: scan a barcode ----------
const scanning = ref(false)
function scanned(item) {
  const more = preview.value?.counted_by === 'barcode' ? preview.value.items : [] // scan a few things for one meal
  preview.value = { items: [...more, item].slice(0, 30), unknown: [], counted_by: 'barcode' }
  text.value = preview.value.items.map((i) => `${i.name}, ${i.amount}`).join('; ').slice(0, 500)
  photoUrl.value = ''
}

// ---------- food: snap a photo ----------
const fileInput = ref(null)
const photoUrl = ref('')
const snapping = ref(false)
const fixing = ref(false)
const fixText = ref('')

async function onPhoto(ev) {
  const file = ev.target.files?.[0]
  ev.target.value = ''
  if (!file) return
  error.value = ''
  preview.value = null
  snapping.value = true
  try {
    const dataUrl = await shrink(file)
    photoUrl.value = dataUrl
    const r = await api('/me/food/photo', {
      method: 'POST',
      body: { image: dataUrl.split(',')[1], media_type: 'image/jpeg', note: text.value.trim() || null },
    })
    preview.value = { ...r, photo: true }
    fixText.value = r.description
    fixing.value = !r.sure
    text.value = r.description
  } catch (e) {
    error.value = e.message
    photoUrl.value = ''
  } finally {
    snapping.value = false
  }
}

async function recount() {
  counting.value = true
  try {
    const r = await api('/me/food/count', { method: 'POST', body: { text: fixText.value } })
    text.value = fixText.value
    preview.value = { ...r, photo: true, caption: 'Thanks for fixing it! 🙌', sure: true }
    fixing.value = false
  } catch (e) {
    error.value = e.message
  } finally {
    counting.value = false
  }
}

const previewTotal = computed(() => Math.round((preview.value?.items || []).reduce((a, i) => a + i.calories, 0)))

async function addIt() {
  saving.value = true
  try {
    await api('/me/food', {
      method: 'POST',
      body: {
        day: day.value, meal: meal.value, items: preview.value.items,
        text: (preview.value.photo ? '📷 ' : '') + text.value,
        counted_by: preview.value.photo ? 'photo' : preview.value.counted_by,
      },
    })
    chime()
    shareOffer.value = preview.value.photo && myGroups.value.length ? { dataUrl: photoUrl.value, caption: text.value } : null
    sharedTo.value = []
    text.value = ''
    preview.value = null
    photoUrl.value = ''
    await loadDay()
  } catch (e) {
    error.value = e.message
  } finally {
    saving.value = false
  }
}

async function shareTo(g) {
  try {
    await api(`/groups/${g.id}/chat/photo`, {
      method: 'POST',
      body: { image: shareOffer.value.dataUrl.split(',')[1], media_type: 'image/jpeg', caption: shareOffer.value.caption },
    })
    sharedTo.value.push(g.id)
  } catch (e) {
    error.value = e.message
  }
}

async function removeFood(f) {
  await api('/me/food/' + f.id, { method: 'DELETE' })
  await loadDay()
}

const byMeal = computed(() => MEALS.map((m) => ({ ...m, foods: (data.value?.foods || []).filter((f) => f.meal === m.v) })).filter((m) => m.foods.length))

// ---------- steps and workout ----------
const steps = ref(null)
const moveSaved = ref(false)
let saveTimer = null

function saveMove() {
  clearTimeout(saveTimer)
  saveTimer = setTimeout(async () => {
    try {
      await api('/me/activity/' + day.value, {
        method: 'PUT',
        body: { steps: Number(steps.value) || 0 },
      })
      moveSaved.value = true
      setTimeout(() => (moveSaved.value = false), 1500)
      const w = await api('/me/health/week?end=' + day.value)
      week.value = w.days
    } catch (e) {
      error.value = e.message
    }
  }, 600)
}
function addSteps(n) {
  steps.value = Math.max(0, (Number(steps.value) || 0) + n)
  saveMove()
}

// ---------- week bars ----------
const maxSteps = computed(() => Math.max(stepGoal.value, ...week.value.map((d) => d.steps)))
const dayLetter = (d) => parseYmd(d).toLocaleDateString(undefined, { weekday: 'narrow' })
</script>

<template>
  <section class="band">
    <v-container class="narrow">
      <div class="d-flex align-center">
        <v-btn icon="mdi-chevron-left" variant="text" color="white" aria-label="Day before" @click="day = addDays(day, -1)" />
        <div class="flex-grow-1 text-center">
          <h1 class="fun-title mb-0">{{ dayLabel }}</h1>
          <p class="mb-0 text-body-2"><v-icon icon="mdi-lock" size="16" /> Only you can see this page</p>
        </div>
        <v-btn icon="mdi-chevron-right" variant="text" color="white" :disabled="day >= today" aria-label="Next day" @click="day = addDays(day, 1)" />
      </div>
    </v-container>
  </section>

  <v-container class="lift narrow d-grid">
    <v-alert v-if="error" type="error" variant="tonal" rounded="lg" closable @click:close="error = ''">{{ error }}</v-alert>

    <v-card v-if="day && !profile" class="chunky pa-5" elevation="0" to="/health/setup">
      <div class="d-flex align-center ga-3">
        <v-icon icon="mdi-human-handsup" size="40" color="secondary" />
        <div>
          <div class="fun-title text-h6">Tell us about you first</div>
          <p class="text-body-2 text-medium-emphasis mb-0">Add your height, weight and habits to get your BMI and daily guide.</p>
        </div>
      </div>
    </v-card>

    <!-- my plan -->
    <v-card v-if="profile && myPlan?.coach_on" class="chunky pa-4 plan-card" elevation="0" to="/plan">
      <div class="d-flex align-center ga-3">
        <v-icon icon="mdi-auto-fix" size="36" color="secondary" />
        <div class="flex-grow-1" style="min-width: 0">
          <template v-if="myPlan.plan">
            <div class="text-caption font-weight-bold">Day {{ myPlan.day_number }} · {{ myPlan.plan.title }}</div>
            <div class="fun-title text-h6 text-truncate">{{ myPlan.paused ? 'Training is paused. Rest up.' : myPlan.rest ? 'Today: your planned rest day' : `Today: ${myPlan.today_move.activity}${myPlan.today_move.minutes ? ` · ${myPlan.today_move.minutes} min` : ''}` }}</div>
          </template>
          <template v-else-if="myPlan.next">
            <div class="text-caption font-weight-bold">Starts {{ new Date(myPlan.next.started_on + 'T12:00').toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'short' }) }}</div>
            <div class="fun-title text-h6 text-truncate">{{ myPlan.next.title }}</div>
          </template>
          <template v-else>
            <div class="fun-title text-h6">Get a plan</div>
            <div class="text-body-2 text-medium-emphasis">The coach writes 3 plans that fit you. Pick one!</div>
          </template>
        </div>
        <v-icon icon="mdi-chevron-right" />
      </div>
    </v-card>

    <!-- today's numbers -->
    <v-card v-if="data" class="chunky pa-5" elevation="0">
      <div class="d-flex align-center mb-3">
        <h2 class="fun-title">What I've eaten</h2>
        <v-spacer />
        <v-chip v-if="profile?.bmi" size="small" variant="tonal" to="/health/setup">BMI {{ profile.bmi.value }}</v-chip>
      </div>
      <div class="rings">
        <div v-for="r in ring" :key="r.k" class="text-center">
          <v-progress-circular :model-value="pct(r.v, r.g)" :color="r.color" size="88" width="10" bg-color="surface-variant">
            <span class="fun-title text-subtitle-1">{{ r.v }}</span>
          </v-progress-circular>
          <div class="font-weight-bold text-body-2 mt-1">{{ r.k }}</div>
          <div class="text-caption text-medium-emphasis">{{ r.g ? `of ${r.g} ${r.unit}` : r.unit }}</div>
        </div>
      </div>
      <p class="text-body-2 text-center mt-3 mb-0">Carbs <b>{{ Math.round(data.totals.carbs_g) }}</b>{{ guide ? ` of ${guide.carbs_g}` : '' }} g · Fat <b>{{ Math.round(data.totals.fat_g) }}</b>{{ guide ? ` of ${guide.fat_g}` : '' }} g</p>
      <p v-if="guide" class="text-caption text-medium-emphasis mb-0 mt-3">Daily guide worked out from your height, weight, age and workouts. It's a rough guide, not medical advice.</p>
    </v-card>

    <!-- add food -->
    <v-card v-if="data" class="chunky pa-5" elevation="0">
      <h2 class="fun-title mb-1">What did you eat?</h2>
      <p class="text-body-2 text-medium-emphasis mb-3">Type it like you'd tell a friend{{ canSpeak ? ', or tap the mic and say it' : '' }}. Example: "2 rotis, a bowl of dal and some salad". For packaged food, scan the barcode.</p>
      <div class="d-flex flex-wrap ga-2 mb-3">
        <v-chip v-for="m in MEALS" :key="m.v" :prepend-icon="m.i" :color="meal === m.v ? 'secondary' : undefined" :variant="meal === m.v ? 'flat' : 'outlined'" @click="meal = m.v">{{ m.t }}</v-chip>
      </div>
      <div class="d-flex ga-2 align-start">
        <v-textarea v-model="text" :label="listening ? 'Listening… speak now' : 'I had…'" rows="2" auto-grow maxlength="500" hide-details class="flex-grow-1" />
        <v-btn v-if="canSpeak" :color="listening ? 'secondary' : 'primary'" :variant="listening ? 'flat' : 'tonal'" icon height="56" width="56" :class="{ pulse: listening }" :aria-label="listening ? 'Stop listening' : 'Speak what you ate'" @click="toggleMic">
          <v-icon :icon="listening ? 'mdi-stop' : 'mdi-microphone'" size="28" />
        </v-btn>
      </div>
      <div class="d-flex ga-2 mt-3">
        <v-btn color="secondary" size="large" class="flex-grow-1" prepend-icon="mdi-calculator-variant" :loading="counting && !preview" :disabled="text.trim().length < 2 || snapping" @click="countIt">Count it</v-btn>
        <v-btn v-if="claudeOn" color="primary" size="large" variant="tonal" prepend-icon="mdi-camera" :loading="snapping" @click="fileInput.click()">Photo</v-btn>
      </div>
      <v-btn block variant="text" color="primary" class="mt-2" prepend-icon="mdi-barcode-scan" @click="scanning = true">{{ preview?.counted_by === 'barcode' ? 'Scan another pack' : 'Scan a barcode' }}</v-btn>
      <BarcodeScanner v-model="scanning" @add="scanned" />
      <input ref="fileInput" type="file" accept="image/*" capture="environment" hidden @change="onPhoto" />
      <p v-if="snapping" class="text-body-2 text-center mt-2 mb-0">Having a good look at your plate… 👀</p>

      <v-expand-transition>
        <div v-if="preview" class="preview mt-4 pa-3">
          <template v-if="preview.photo">
            <div class="d-flex ga-3 align-start mb-3">
              <img :src="photoUrl" alt="Your meal" class="snap" />
              <div class="bubble">{{ preview.caption }}</div>
            </div>
            <v-alert v-if="!preview.sure && preview.question" color="primary" variant="tonal" rounded="lg" density="compact" icon="mdi-help-circle" class="mb-3">{{ preview.question }}</v-alert>
            <div v-if="fixing" class="mb-3">
              <v-textarea v-model="fixText" label="Fix it: what's really on the plate?" rows="2" auto-grow maxlength="500" hide-details bg-color="surface" />
              <v-btn block class="mt-2" color="primary" prepend-icon="mdi-check" :loading="counting" :disabled="fixText.trim().length < 2" @click="recount">Count my version</v-btn>
            </div>
          </template>
          <div class="d-flex align-center mb-1">
            <b>Here's what I counted</b>
            <v-spacer />
            <span class="fun-title text-h6 text-secondary">{{ previewTotal }} kcal</span>
          </div>
          <div v-for="(it, i) in preview.items" :key="i" class="item d-flex align-center py-2">
            <div class="flex-grow-1" style="min-width: 0">
              <div class="font-weight-bold text-capitalize">{{ it.name }}</div>
              <div class="text-caption text-medium-emphasis">{{ it.amount }} · P {{ it.protein_g }} g · C {{ it.carbs_g }} g · F {{ it.fat_g }} g · Fibre {{ it.fiber_g }} g</div>
            </div>
            <b class="mx-2">{{ Math.round(it.calories) }}</b>
            <v-btn icon="mdi-close" size="small" variant="text" :aria-label="`Remove ${it.name}`" @click="dropItem(i)" />
          </div>
          <p v-if="preview.unknown?.length" class="text-caption mb-2 mt-1"><v-icon icon="mdi-help-circle-outline" size="14" /> I didn't recognise: <b>{{ preview.unknown.join(', ') }}</b>. Try other words, or add it as a separate line.</p>
          <p v-if="preview.counted_by === 'barcode'" class="text-caption text-medium-emphasis mb-2">Data from <a href="https://world.openfoodfacts.org" target="_blank" rel="noopener">Open Food Facts</a>. If it looks wrong, trust the label.</p>
          <p v-else class="text-caption text-medium-emphasis mb-2">{{ preview.photo ? 'Guessed from your photo: a rough estimate.' : preview.counted_by === 'claude' ? 'Counted by Claude.' : 'Counted from our food list.' }} Numbers are estimates for typical home servings.
            <a v-if="preview.photo && !fixing" href="#" @click.prevent="fixing = true">Not quite right? Fix it</a></p>
          <div class="d-flex ga-2">
            <v-btn variant="text" @click="preview = null; photoUrl = ''">{{ preview.photo ? 'Cancel' : 'Change' }}</v-btn>
            <v-spacer />
            <v-btn color="success" prepend-icon="mdi-plus" :loading="saving" @click="addIt">Add to {{ MEALS.find((m) => m.v === meal).t.toLowerCase() }}</v-btn>
          </div>
        </div>
      </v-expand-transition>

      <v-expand-transition>
        <div v-if="shareOffer" class="share mt-4 pa-3">
          <div class="d-flex ga-3 align-center mb-2">
            <img :src="shareOffer.dataUrl" alt="Your meal" class="snap small" />
            <div class="flex-grow-1">
              <b>Saved! Show it off? 📸</b>
              <div class="text-caption text-medium-emphasis">Share this photo in a group chat. Coach Splash will comment. Your numbers stay private.</div>
            </div>
            <v-btn icon="mdi-close" size="small" variant="text" aria-label="No thanks" @click="shareOffer = null" />
          </div>
          <div class="d-flex flex-wrap ga-2">
            <v-chip v-for="g in myGroups" :key="g.id" :disabled="sharedTo.includes(g.id)" :prepend-icon="sharedTo.includes(g.id) ? 'mdi-check' : 'mdi-share'" color="primary" :variant="sharedTo.includes(g.id) ? 'flat' : 'outlined'" @click="shareTo(g)">{{ g.name }}</v-chip>
          </div>
        </div>
      </v-expand-transition>

      <!-- the day's food -->
      <div v-for="m in byMeal" :key="m.v" class="mt-5">
        <div class="d-flex align-center mb-1">
          <v-icon :icon="m.i" class="mr-2" color="secondary" />
          <b>{{ m.t }}</b>
          <v-spacer />
          <span class="text-medium-emphasis text-body-2">{{ Math.round(m.foods.reduce((a, f) => a + f.calories, 0)) }} kcal</span>
        </div>
        <div v-for="f in m.foods" :key="f.id" class="logged d-flex align-center pa-2 mb-1">
          <div class="flex-grow-1" style="min-width: 0">
            <div class="text-body-2 text-truncate">{{ f.text }}</div>
            <div class="text-caption text-medium-emphasis">{{ Math.round(f.calories) }} kcal · protein {{ Math.round(f.protein_g) }} g · fibre {{ Math.round(f.fiber_g) }} g</div>
          </div>
          <v-btn icon="mdi-delete-outline" size="small" variant="text" :aria-label="`Delete ${f.text}`" @click="removeFood(f)" />
        </div>
      </div>
    </v-card>

    <v-card class="chunky pa-4" elevation="0" to="/body">
      <div class="d-flex align-center ga-3">
        <span class="text-h4" aria-hidden="true">📏</span>
        <div class="flex-grow-1"><div class="fun-title text-h6">My measurements</div><div class="text-body-2 text-medium-emphasis">Weight, waist, arms and more, over time</div></div>
        <v-icon icon="mdi-chevron-right" />
      </div>
    </v-card>

    <!-- workouts -->
    <v-card v-if="data" class="chunky pa-5" elevation="0">
      <div class="d-flex align-center mb-3">
        <h2 class="fun-title mb-0">Workouts</h2>
        <v-spacer />
        <v-btn variant="text" append-icon="mdi-arrow-right" :to="day < today ? `/train?day=${day}` : '/train'">My training</v-btn>
      </div>
      <DayWorkouts :day="day" :today="today" />
    </v-card>

    <!-- steps -->
    <v-card v-if="data" class="chunky pa-5" elevation="0">
      <div class="d-flex align-center mb-1">
        <h2 class="fun-title">Steps</h2>
        <v-spacer />
        <v-fade-transition><v-chip v-if="moveSaved" color="success" size="small" prepend-icon="mdi-check">Saved</v-chip></v-fade-transition>
      </div>
      <p class="text-body-2 text-medium-emphasis mb-3">Copy today's steps from your phone's health app or watch.</p>
      <div class="d-flex ga-2 align-center">
        <v-text-field v-model="steps" type="number" inputmode="numeric" label="Steps" prepend-inner-icon="mdi-shoe-print" hide-details class="flex-grow-1" @update:model-value="saveMove" />
        <v-btn variant="tonal" height="48" @click="addSteps(1000)">+1k</v-btn>
      </div>
      <v-progress-linear :model-value="pct(Number(steps) || 0, stepGoal)" color="primary" height="12" rounded class="mt-3" />
      <div class="text-caption text-medium-emphasis mt-1">{{ (Number(steps) || 0).toLocaleString() }} of {{ stepGoal.toLocaleString() }} steps<span v-if="(Number(steps) || 0) >= stepGoal"> 🎉 goal hit!</span></div>

      <p class="font-weight-bold mt-4 mb-2">Last 7 days</p>
      <div class="bars">
        <div v-for="d in week" :key="d.day" class="bar-col" :title="`${d.steps.toLocaleString()} steps · ${d.calories} kcal`">
          <div class="bar-wrap"><div class="bar" :class="{ hit: d.steps >= stepGoal }" :style="{ height: pct(d.steps, maxSteps) + '%' }" /></div>
          <div class="text-caption" :class="{ 'font-weight-bold': d.day === day }">{{ dayLetter(d.day) }}</div>
        </div>
      </div>
      <div class="text-caption text-medium-emphasis">Steps each day. Teal bars hit your goal.</div>
    </v-card>
  </v-container>
</template>

<style scoped>
.narrow { max-width: 640px; }
.plan-card { border-color: rgba(var(--v-theme-secondary), .35) !important; }
.d-grid { display: grid; gap: 18px; grid-template-columns: minmax(0, 1fr); }
.rings { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 4px; }
.snap.small { width: 56px; height: 56px; }
.share { border: 2px dashed rgba(var(--v-theme-primary), .4); border-radius: 16px; }
.snap { width: 92px; height: 92px; object-fit: cover; border-radius: 14px; flex-shrink: 0; }
.bubble { position: relative; background: rgb(var(--v-theme-surface)); border-radius: 16px; padding: 10px 12px; font-weight: 700; }
.preview { background: rgb(var(--v-theme-surface-variant)); border-radius: 16px; }
.item + .item { border-top: 1px dashed rgba(var(--v-theme-on-surface), .15); }
.logged { background: rgb(var(--v-theme-surface-variant)); border-radius: 12px; }
.pulse { animation: pulse 1.2s ease-in-out infinite; }
@keyframes pulse { 50% { box-shadow: 0 0 0 10px rgba(255, 107, 74, .25); } }
.bars { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 8px; align-items: end; }
.bar-col { text-align: center; }
.bar-wrap { height: 80px; display: flex; align-items: flex-end; background: rgb(var(--v-theme-surface-variant)); border-radius: 8px; overflow: hidden; }
.bar { width: 100%; background: rgb(var(--v-theme-primary)); border-radius: 8px 8px 0 0; min-height: 3px; transition: height .4s; }
.bar.hit { background: rgb(var(--v-theme-success)); }
</style>

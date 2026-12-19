<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api'
import { chime } from '../fun'
import { loadMine, entryFor } from '../myWater'

const route = useRoute()
const loaded = ref(false)
const info = ref(null) // { coach_on, today, plan, options, day_number, today_move }
const hasProfile = ref(true)
const day = ref(null) // today's food + steps
const review = ref(null)
const error = ref('')

const GOALS = ['Lose a little weight', 'Build strength', 'More energy', 'Eat healthier', 'Stay fit and active', 'Better sleep']
const goalPicks = ref([])
const goalNote = ref('')
const asking = ref(false)
const reviewing = ref(false)
const changing = ref(route.query.new === '1')

const WAIT = ['Reading your profile…', 'Picking foods you like…', 'Planning your week…', 'Balancing rest days…', 'Adding a few tips…', 'Almost there…']
const waitMsg = ref(WAIT[0])
let waitTimer = null

async function load() {
  const [p, h] = await Promise.all([api('/me/plan'), api('/me/health')])
  info.value = p
  hasProfile.value = !!(h.profile?.height_cm && h.profile?.weight_kg && h.profile?.age)
  if (p.plan) {
    const [d, r] = await Promise.all([api('/me/health/day/' + p.today), api('/me/review/' + p.today), loadMine()])
    day.value = d
    review.value = r.review
  }
}
onMounted(async () => {
  try { await load() } catch (e) { error.value = e.message }
  loaded.value = true
})
onBeforeUnmount(() => clearInterval(waitTimer))

function togglePick(g) {
  goalPicks.value = goalPicks.value.includes(g) ? goalPicks.value.filter((x) => x !== g) : [...goalPicks.value, g]
}

async function suggest() {
  error.value = ''
  asking.value = true
  let i = 0
  waitMsg.value = WAIT[0]
  waitTimer = setInterval(() => (waitMsg.value = WAIT[Math.min(++i, WAIT.length - 1)]), 4500)
  try {
    const goal = [GOALS.filter((g) => goalPicks.value.includes(g)).join(', '), goalNote.value.trim()].filter(Boolean).join('. ')
    const r = await api('/me/plan/suggest', { method: 'POST', body: { goal: goal || null } })
    info.value.options = r.options
    changing.value = false
    chime()
  } catch (e) {
    error.value = e.message
  } finally {
    clearInterval(waitTimer)
    asking.value = false
  }
}

async function choose(o) {
  error.value = ''
  try {
    await api(`/me/plan/${o.id}/choose`, { method: 'POST' })
    chime()
    await load()
    window.scrollTo({ top: 0, behavior: 'smooth' })
  } catch (e) {
    error.value = e.message
  }
}

async function keepCurrent() {
  changing.value = false
  if (info.value.options.length) {
    await api('/me/plan/options', { method: 'DELETE' })
    info.value.options = []
  }
}

async function stopPlan() {
  await api('/me/plan', { method: 'DELETE' })
  await load()
}

async function reviewDay() {
  error.value = ''
  reviewing.value = true
  try {
    review.value = (await api('/me/review/' + info.value.today, { method: 'POST' })).review
  } catch (e) {
    error.value = e.message
  } finally {
    reviewing.value = false
  }
}

const plan = computed(() => info.value?.plan)
const todayIdx = computed(() => (info.value ? (new Date(info.value.today + 'T12:00').getDay() + 6) % 7 : 0))
const showOptions = computed(() => !plan.value || changing.value || info.value?.options?.length)
const progress = computed(() => {
  if (!plan.value || !day.value) return []
  const t = day.value.totals
  const water = entryFor(info.value.today).glasses
  return [
    { k: 'Water', v: water, g: plan.value.water_glasses, unit: 'glasses', icon: 'mdi-cup-water', color: 'primary', to: '/' },
    { k: 'Calories', v: Math.round(t.calories), g: plan.value.daily_calories, unit: 'kcal', icon: 'mdi-fire', color: 'secondary', to: '/health' },
    { k: 'Protein', v: Math.round(t.protein_g), g: plan.value.protein_g, unit: 'g', icon: 'mdi-arm-flex', color: 'success', to: '/health' },
    { k: 'Steps', v: day.value.activity.steps, g: plan.value.steps, unit: '', icon: 'mdi-shoe-print', color: 'accent', to: '/health' },
  ]
})
const pct = (v, g) => (g ? Math.min(100, Math.round((v / g) * 100)) : 0)
const MEAL_ICONS = { breakfast: 'mdi-coffee', lunch: 'mdi-food', snack: 'mdi-food-apple', dinner: 'mdi-food-turkey' }
const LEVEL = ['Gentle', 'Balanced', 'Stronger']
</script>

<template>
  <section class="band">
    <v-container class="narrow">
      <template v-if="plan && !showOptions">
        <p class="mb-1 font-weight-bold">Day {{ info.day_number }} of your plan</p>
        <h1 class="fun-title">{{ plan.title }}</h1>
        <p class="mb-0">{{ plan.tagline }}</p>
      </template>
      <template v-else>
        <h1 class="fun-title">Get a plan</h1>
        <p class="mb-0">Tell me what you'd like, and the coach will write 3 plans that fit you. <v-icon icon="mdi-lock" size="16" /> Private to you.</p>
      </template>
    </v-container>
  </section>

  <v-container v-if="loaded" class="lift narrow d-grid">
    <v-alert v-if="error" type="error" variant="tonal" rounded="lg" closable @click:close="error = ''">{{ error }}</v-alert>

    <v-card v-if="!info?.coach_on" class="chunky pa-5" elevation="0">
      <div class="fun-title text-h6">The coach is switched off</div>
      <p class="text-body-2 mb-0">The app needs a Claude key on the server to write plans. Ask the app admin.</p>
    </v-card>

    <v-card v-else-if="!hasProfile" class="chunky pa-5" elevation="0" to="/health/setup">
      <div class="d-flex align-center ga-3">
        <v-icon icon="mdi-human-handsup" size="40" color="secondary" />
        <div>
          <div class="fun-title text-h6">First, a little about you</div>
          <p class="text-body-2 text-medium-emphasis mb-0">Add height, weight and age so your plans fit you.</p>
        </div>
      </div>
    </v-card>

    <!-- ===== choose a goal and get 3 plans ===== -->
    <template v-else-if="showOptions">
      <v-card v-if="!info.options.length || changing" class="chunky pa-5" elevation="0">
        <h2 class="fun-title mb-1">What would you like?</h2>
        <p class="text-body-2 text-medium-emphasis mb-3">Pick as many as you like.</p>
        <div class="d-flex flex-wrap ga-2 mb-3">
          <v-chip v-for="g in GOALS" :key="g" :color="goalPicks.includes(g) ? 'secondary' : undefined" :variant="goalPicks.includes(g) ? 'flat' : 'outlined'" :prepend-icon="goalPicks.includes(g) ? 'mdi-check' : undefined" :aria-pressed="goalPicks.includes(g)" @click="togglePick(g)">{{ g }}</v-chip>
        </div>
        <v-text-field v-model="goalNote" label="Anything else? (optional)" placeholder="e.g. lose 4 kg slowly, I have knee pain" maxlength="180" hide-details class="mb-4" />
        <v-btn block color="secondary" size="x-large" prepend-icon="mdi-auto-fix" :loading="asking" @click="suggest">
          Get my 3 plans
          <template #loader><v-progress-circular indeterminate size="22" width="3" class="mr-3" />{{ waitMsg }}</template>
        </v-btn>
        <p class="text-caption text-medium-emphasis mt-2 mb-0">Takes about half a minute. Plans are friendly guides, not medical advice. If you have a health condition, check with your doctor.</p>
        <v-btn v-if="plan && changing" variant="text" class="mt-2" @click="keepCurrent">Keep my current plan</v-btn>
      </v-card>

      <template v-if="info.options.length && !changing">
        <v-card class="chunky pa-4" elevation="0">
          <div class="d-flex align-center flex-wrap ga-1">
            <h2 class="fun-title">Pick one</h2>
            <v-spacer />
            <v-btn variant="text" prepend-icon="mdi-refresh" @click="changing = true">Different plans</v-btn>
          </div>
          <p class="text-body-2 text-medium-emphasis mb-0">Your water and step goals switch to the plan you choose.</p>
          <v-btn v-if="plan" variant="tonal" class="mt-2" @click="keepCurrent">Keep my {{ plan.title }}</v-btn>
        </v-card>
        <v-card v-for="(o, i) in info.options" :key="o.id" class="chunky pa-5 option" elevation="0">
          <v-chip size="small" :color="['success', 'primary', 'secondary'][i]" variant="flat" class="mb-2">{{ LEVEL[i] || 'Plan ' + (i + 1) }}</v-chip>
          <h3 class="fun-title text-h5 mb-1">{{ o.title }}</h3>
          <p class="mb-1">{{ o.tagline }}</p>
          <p class="text-body-2 text-medium-emphasis mb-3">Best for: {{ o.best_for }}</p>
          <div class="targets mb-3">
            <div><v-icon icon="mdi-fire" color="secondary" /><b>{{ o.daily_calories }}</b><span>kcal</span></div>
            <div><v-icon icon="mdi-arm-flex" color="success" /><b>{{ o.protein_g }} g</b><span>protein</span></div>
            <div><v-icon icon="mdi-cup-water" color="primary" /><b>{{ o.water_glasses }}</b><span>glasses</span></div>
            <div><v-icon icon="mdi-shoe-print" color="accent" /><b>{{ (o.steps / 1000).toFixed(o.steps % 1000 ? 1 : 0) }}k</b><span>steps</span></div>
          </div>
          <div class="week mb-3">
            <div v-for="w in o.week" :key="w.day" class="wday" :class="{ rest: w.minutes <= 15 }" :title="w.how">
              <div class="text-caption font-weight-bold">{{ w.day }}</div>
              <div class="wact">{{ w.activity }}</div>
              <div class="text-caption">{{ w.minutes ? w.minutes + 'm' : '' }}</div>
            </div>
          </div>
          <v-expansion-panels variant="accordion" class="mb-3">
            <v-expansion-panel title="A day of food" elevation="0">
              <v-expansion-panel-text>
                <div v-for="(text, meal) in o.sample_day" :key="meal" class="d-flex ga-2 mb-2">
                  <v-icon :icon="MEAL_ICONS[meal]" color="secondary" size="20" />
                  <div><b class="text-capitalize">{{ meal }}:</b> {{ text }}</div>
                </div>
              </v-expansion-panel-text>
            </v-expansion-panel>
            <v-expansion-panel title="Coach's tips" elevation="0">
              <v-expansion-panel-text>
                <ul class="pl-4"><li v-for="t in o.tips" :key="t" class="mb-1">{{ t }}</li></ul>
              </v-expansion-panel-text>
            </v-expansion-panel>
          </v-expansion-panels>
          <v-btn block color="secondary" size="large" prepend-icon="mdi-check" @click="choose(o)">Choose this plan</v-btn>
        </v-card>
      </template>
    </template>

    <!-- ===== my active plan, today ===== -->
    <template v-else-if="plan">
      <v-card class="chunky pa-5 move" elevation="0">
        <div class="text-overline">Today's move</div>
        <div class="d-flex align-center ga-3">
          <v-icon :icon="info.today_move.minutes > 15 ? 'mdi-run-fast' : 'mdi-sofa'" size="44" color="secondary" />
          <div>
            <div class="fun-title text-h5">{{ info.today_move.activity }}<span v-if="info.today_move.minutes" class="text-secondary"> · {{ info.today_move.minutes }} min</span></div>
            <div class="text-body-2">{{ info.today_move.how }}</div>
          </div>
        </div>
        <v-btn class="mt-3" variant="tonal" to="/health" prepend-icon="mdi-pencil">Log steps & workout</v-btn>
      </v-card>

      <v-card class="chunky pa-5" elevation="0">
        <h2 class="fun-title mb-3">Today so far</h2>
        <RouterLink v-for="p in progress" :key="p.k" :to="p.to" class="prow">
          <v-icon :icon="p.icon" :color="p.color" />
          <div class="flex-grow-1">
            <div class="d-flex"><b>{{ p.k }}</b><v-spacer /><span class="text-body-2">{{ p.v.toLocaleString() }} / {{ p.g.toLocaleString() }} {{ p.unit }}</span></div>
            <v-progress-linear :model-value="pct(p.v, p.g)" :color="p.color" height="10" rounded />
          </div>
        </RouterLink>
      </v-card>

      <v-card class="chunky pa-5" elevation="0">
        <h2 class="fun-title mb-1">Food ideas for today</h2>
        <p class="text-body-2 text-medium-emphasis mb-3">Swap freely: there are more ideas below.</p>
        <div v-for="(text, meal) in plan.sample_day" :key="meal" class="d-flex ga-2 mb-3">
          <v-icon :icon="MEAL_ICONS[meal]" color="secondary" />
          <div><b class="text-capitalize">{{ meal }}:</b> {{ text }}</div>
        </div>
        <div class="d-flex flex-wrap ga-2">
          <v-chip v-for="m in plan.meal_ideas" :key="m" size="small" variant="tonal">{{ m }}</v-chip>
        </div>
      </v-card>

      <!-- review -->
      <v-card class="chunky pa-5 review" elevation="0">
        <div class="d-flex align-center mb-2">
          <h2 class="fun-title">How did today go?</h2>
          <v-spacer />
          <span v-if="review" class="text-h4">{{ review.emoji }}</span>
        </div>
        <template v-if="review">
          <p class="fun-title text-h6 mb-3">{{ review.headline }}</p>
          <p class="font-weight-bold mb-1 text-success"><v-icon icon="mdi-star" /> Wins</p>
          <ul class="pl-4 mb-3"><li v-for="w in review.wins" :key="w" class="mb-1">{{ w }}</li></ul>
          <p class="font-weight-bold mb-1 text-secondary"><v-icon icon="mdi-lightbulb-on" /> Try next</p>
          <ul class="pl-4 mb-3"><li v-for="t in review.try_next" :key="t" class="mb-1">{{ t }}</li></ul>
          <v-alert color="primary" variant="tonal" rounded="lg" icon="mdi-weather-sunset-up">{{ review.tomorrow }}</v-alert>
        </template>
        <p v-else class="text-body-2 text-medium-emphasis">Log your water, food and steps, then ask the coach to look at your day. Best in the evening!</p>
        <v-btn block class="mt-3" color="secondary" :variant="review ? 'tonal' : 'flat'" size="large" prepend-icon="mdi-message-star" :loading="reviewing" @click="reviewDay">{{ review ? 'Review again' : 'Review my day' }}</v-btn>
      </v-card>

      <v-card class="chunky pa-5" elevation="0">
        <h2 class="fun-title mb-3">This week</h2>
        <div class="week">
          <div v-for="(w, i) in plan.week" :key="w.day" class="wday" :class="{ rest: w.minutes <= 15, now: i === todayIdx }" :title="w.how">
            <div class="text-caption font-weight-bold">{{ w.day }}</div>
            <div class="wact">{{ w.activity }}</div>
            <div class="text-caption">{{ w.minutes ? w.minutes + 'm' : '' }}</div>
          </div>
        </div>
        <p class="font-weight-bold mt-4 mb-1">Coach's tips</p>
        <ul class="pl-4"><li v-for="t in plan.tips" :key="t" class="mb-1">{{ t }}</li></ul>
        <div class="d-flex mt-4">
          <v-btn variant="text" prepend-icon="mdi-swap-horizontal" @click="changing = true">Change plan</v-btn>
          <v-spacer />
          <v-btn variant="text" color="error" @click="stopPlan">Stop plan</v-btn>
        </div>
      </v-card>
    </template>
  </v-container>
</template>

<style scoped>
.narrow { max-width: 640px; }
.d-grid { display: grid; gap: 18px; grid-template-columns: minmax(0, 1fr); }
.targets { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 6px; text-align: center; }
.targets > div { background: rgb(var(--v-theme-surface-variant)); border-radius: 14px; padding: 8px 2px; display: flex; flex-direction: column; align-items: center; }
.targets b { font: 700 17px Fredoka, sans-serif; }
.targets span { font-size: 11px; opacity: .7; }
.week { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 4px; }
.wday { background: rgba(var(--v-theme-primary), .14); border-radius: 12px; padding: 6px 2px; text-align: center; min-height: 82px; }
.wday.rest { background: rgb(var(--v-theme-surface-variant)); opacity: .8; }
.wday.now { outline: 3px solid rgb(var(--v-theme-secondary)); }
.wact { font-size: 10.5px; line-height: 1.15; margin: 3px 0; word-break: break-word; hyphens: auto; }
.prow { display: flex; gap: 12px; align-items: center; color: inherit; text-decoration: none; margin-bottom: 14px; }
.move { border-color: rgba(var(--v-theme-secondary), .35) !important; }
</style>

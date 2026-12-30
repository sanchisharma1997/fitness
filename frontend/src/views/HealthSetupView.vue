<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, session, setUser } from '../api'

const route = useRoute()
const router = useRouter()
const first = route.query.first === '1'
// new people carry on to the group they were joining (only ever a page of this app)
const next = /^\/(?![/\\])/.test(String(route.query.next || '')) ? String(route.query.next) : ''
const joining = next.startsWith('/join/')
const name = ref(session.user?.name || '')

const FOOD = [
  { v: 'veg', t: 'Vegetarian', i: 'mdi-leaf' },
  { v: 'egg', t: 'Veg + eggs', i: 'mdi-egg' },
  { v: 'nonveg', t: 'Non-veg', i: 'mdi-food-drumstick' },
  { v: 'vegan', t: 'Vegan', i: 'mdi-sprout' },
  { v: 'jain', t: 'Jain', i: 'mdi-flower-tulip' },
]
const MOVES = [
  { v: 'walk', t: 'Walk', i: 'mdi-walk' },
  { v: 'run', t: 'Run', i: 'mdi-run' },
  { v: 'yoga', t: 'Yoga', i: 'mdi-meditation' },
  { v: 'gym', t: 'Gym', i: 'mdi-dumbbell' },
  { v: 'home', t: 'Indoor / home', i: 'mdi-home' },
  { v: 'outdoor', t: 'Outdoor', i: 'mdi-pine-tree' },
  { v: 'cycle', t: 'Cycling', i: 'mdi-bike' },
  { v: 'swim', t: 'Swimming', i: 'mdi-swim' },
  { v: 'sport', t: 'Sport', i: 'mdi-badminton' },
  { v: 'dance', t: 'Dance', i: 'mdi-human-female-dance' },
]

const f = reactive({
  height_cm: null, weight_kg: null, age: null, sex: null, food_pref: null, food_notes: '',
  workout_types: [], workout_minutes: 30, workout_days: 3, step_goal: 8000,
})
const feet = ref(true) // Indian families usually say 5 ft 4 in
const ft = ref(null)
const inch = ref(null)
const loaded = ref(false)
const busy = ref(false)
const error = ref('')

onMounted(async () => {
  const { profile } = await api('/me/health')
  if (profile) {
    Object.assign(f, profile, { food_notes: profile.food_notes || '' })
    fromCm()
  }
  loaded.value = true
})

function fromCm() {
  if (!f.height_cm) return
  const totalIn = f.height_cm / 2.54
  ft.value = Math.floor(totalIn / 12)
  inch.value = Math.round(totalIn - ft.value * 12)
  if (inch.value === 12) { ft.value += 1; inch.value = 0 }
}
function fromFeet() {
  const total = (Number(ft.value) || 0) * 12 + (Number(inch.value) || 0)
  f.height_cm = total ? Math.round(total * 2.54) : null
}

const bmi = computed(() => {
  if (!f.height_cm || !f.weight_kg) return null
  const v = f.weight_kg / (f.height_cm / 100) ** 2
  if (!isFinite(v) || v < 8 || v > 90) return null
  const zone = v < 18.5 ? ['Below the healthy range', 'info'] : v < 25 ? ['In the healthy range', 'success'] : v < 30 ? ['Above the healthy range', 'accent'] : ['Well above the healthy range', 'secondary']
  return { value: v.toFixed(1), label: zone[0], color: zone[1], pos: Math.min(100, Math.max(0, ((v - 15) / 20) * 100)) }
})

const timeLabel = computed(() => {
  const m = f.workout_minutes
  if (!m) return 'None yet'
  const h = Math.floor(m / 60)
  return (h ? `${h} h ` : '') + (m % 60 ? `${m % 60} min` : '')
})

function toggleMove(v) {
  const i = f.workout_types.indexOf(v)
  i >= 0 ? f.workout_types.splice(i, 1) : f.workout_types.push(v)
}

const num = (v) => (v === '' || v === null || v === undefined ? null : Number(v))

async function save() {
  error.value = ''
  if (first && !name.value.trim()) {
    error.value = 'Please add a name your friends will know'
    return
  }
  busy.value = true
  try {
    if (first && name.value.trim() !== session.user?.name) setUser(await api('/me', { method: 'PATCH', body: { name: name.value.trim() } }))
    await api('/me/health', {
      method: 'PUT',
      body: { ...f, height_cm: num(f.height_cm), weight_kg: num(f.weight_kg), age: num(f.age) },
    })
    router.replace(next || (first ? '/plan?new=1' : '/health'))
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="band">
    <v-container class="narrow">
      <h1 class="fun-title">{{ first ? 'Welcome! A little about you' : 'My body & habits' }}</h1>
      <p class="mb-0"><v-icon icon="mdi-lock" size="18" /> Private: only you can see this. Your groups see your water and how many goals you met, never which ones.</p>
    </v-container>
  </section>

  <v-container v-if="loaded" class="lift narrow d-grid">
    <v-card v-if="first" class="chunky pa-5" elevation="0">
      <h2 class="fun-title mb-3">What should we call you?</h2>
      <v-text-field v-model="name" label="Name your groups see" maxlength="80" autocomplete="given-name" hide-details />
      <p class="text-body-2 text-medium-emphasis mt-3 mb-0">The rest is just for you. It helps us work out your daily goals{{ joining ? ', and then we\'ll take you to your group' : '' }}.</p>
    </v-card>

    <v-card class="chunky pa-5" elevation="0">
      <h2 class="fun-title mb-3">My body</h2>

      <div class="d-flex align-center mb-3">
        <span class="font-weight-bold">Height</span>
        <v-spacer />
        <v-btn-toggle v-model="feet" density="compact" rounded="pill" color="primary" mandatory variant="outlined" @update:model-value="(v) => v && fromCm()">
          <v-btn :value="true" size="small">ft / in</v-btn>
          <v-btn :value="false" size="small">cm</v-btn>
        </v-btn-toggle>
      </div>
      <div v-if="feet" class="d-flex ga-2">
        <v-text-field v-model="ft" type="number" inputmode="numeric" label="Feet" suffix="ft" min="3" max="8" @update:model-value="fromFeet" />
        <v-text-field v-model="inch" type="number" inputmode="numeric" label="Inches" suffix="in" min="0" max="11" @update:model-value="fromFeet" />
      </div>
      <v-text-field v-else v-model="f.height_cm" type="number" inputmode="decimal" label="Height" suffix="cm" @update:model-value="fromCm" />

      <div class="d-flex ga-2">
        <v-text-field v-model="f.weight_kg" type="number" inputmode="decimal" label="Weight" suffix="kg" />
        <v-text-field v-model="f.age" type="number" inputmode="numeric" label="Age" suffix="years" />
      </div>

      <div class="bmi pa-4 mb-4" v-if="bmi">
        <div class="text-caption text-medium-emphasis">Your BMI (worked out for you)</div>
        <div class="d-flex align-center flex-wrap ga-2">
          <div class="fun-title text-h3">{{ bmi.value }}</div>
          <v-chip :color="bmi.color" variant="flat" class="font-weight-bold">{{ bmi.label }}</v-chip>
        </div>
        <div class="scale mt-3"><span class="dot" :style="{ left: bmi.pos + '%' }" /></div>
        <div class="ticks text-caption text-medium-emphasis mt-1"><span v-for="t in [15, 18.5, 25, 30, 35]" :key="t" :style="{ left: ((t - 15) / 20) * 100 + '%' }">{{ t }}</span></div>
        <p class="text-caption text-medium-emphasis mb-0 mt-2">BMI = weight ÷ height². It's a quick guide, not the full picture: muscle, age and build all matter.</p>
      </div>
      <p v-else class="text-body-2 text-medium-emphasis">Add height and weight to see your BMI.</p>

      <p class="font-weight-bold mb-2">For your daily calorie guide <span class="text-medium-emphasis font-weight-regular">(optional)</span></p>
      <v-chip-group v-model="f.sex" color="secondary" selected-class="font-weight-bold">
        <v-chip value="female" filter variant="outlined">Female</v-chip>
        <v-chip value="male" filter variant="outlined">Male</v-chip>
      </v-chip-group>
    </v-card>

    <v-card class="chunky pa-5" elevation="0">
      <h2 class="fun-title mb-3">How I eat</h2>
      <div class="d-flex flex-wrap ga-2 mb-4">
        <v-chip v-for="o in FOOD" :key="o.v" size="large" :prepend-icon="o.i" :color="f.food_pref === o.v ? 'secondary' : undefined" :variant="f.food_pref === o.v ? 'flat' : 'outlined'" @click="f.food_pref = f.food_pref === o.v ? null : o.v">{{ o.t }}</v-chip>
      </div>
      <v-text-field v-model="f.food_notes" label="Allergies or foods I avoid (optional)" placeholder="e.g. no peanuts, less sugar" maxlength="300" hide-details />
    </v-card>

    <v-card class="chunky pa-5" elevation="0">
      <h2 class="fun-title mb-3">How I move</h2>
      <p class="font-weight-bold mb-2">I like to… <span class="text-medium-emphasis font-weight-regular">(pick any)</span></p>
      <div class="d-flex flex-wrap ga-2 mb-5">
        <v-chip v-for="o in MOVES" :key="o.v" :prepend-icon="o.i" :color="f.workout_types.includes(o.v) ? 'primary' : undefined" :variant="f.workout_types.includes(o.v) ? 'flat' : 'outlined'" @click="toggleMove(o.v)">{{ o.t }}</v-chip>
      </div>

      <p class="font-weight-bold mb-2">Days a week I work out: <span class="text-secondary fun-title text-h6">{{ f.workout_days }}</span></p>
      <div class="days mb-5">
        <button v-for="n in 8" :key="n" class="day" :class="{ on: f.workout_days === n - 1 }" :aria-label="`${n - 1} days a week`" @click="f.workout_days = n - 1">{{ n - 1 }}</button>
      </div>

      <p class="font-weight-bold mb-0">Time per workout day: <span class="text-secondary fun-title text-h6">{{ timeLabel }}</span></p>
      <v-slider v-model="f.workout_minutes" :min="0" :max="180" :step="5" color="primary" hide-details class="mb-4" />

      <p class="font-weight-bold mb-0">Daily step goal: <span class="text-secondary fun-title text-h6">{{ f.step_goal.toLocaleString() }}</span></p>
      <v-slider v-model="f.step_goal" :min="2000" :max="20000" :step="500" color="primary" hide-details />
    </v-card>

    <v-alert v-if="error" type="error" variant="tonal" rounded="lg">{{ error }}</v-alert>
    <div class="d-flex ga-2">
      <v-btn v-if="first" variant="text" :to="next || '/'">Skip for now</v-btn>
      <v-spacer />
      <v-btn color="secondary" size="x-large" :loading="busy" :prepend-icon="first && !next ? 'mdi-auto-fix' : 'mdi-check'" @click="save">{{ !first ? 'Save' : next ? 'Save & continue' : 'Save & get a plan' }}</v-btn>
    </div>
  </v-container>
</template>

<style scoped>
.narrow { max-width: 640px; }
.d-grid { display: grid; gap: 18px; grid-template-columns: minmax(0, 1fr); }
.bmi { background: rgb(var(--v-theme-surface-variant)); border-radius: 18px; }
.scale { position: relative; height: 12px; border-radius: 6px;
  background: linear-gradient(90deg, #4aa3df 0 17.5%, #06b6a4 17.5% 50%, #ffb703 50% 75%, #ff6b4a 75%); }
.dot { position: absolute; top: 50%; width: 22px; height: 22px; border-radius: 50%; background: #fff; border: 4px solid rgb(var(--v-theme-on-surface)); transform: translate(-50%, -50%); transition: left .3s; }
.ticks { position: relative; height: 18px; }
.ticks span { position: absolute; transform: translateX(-50%); }
.days { display: grid; grid-template-columns: repeat(8, minmax(0, 1fr)); gap: 6px; }
.day { aspect-ratio: 1; border-radius: 50%; border: 2px solid rgba(var(--v-theme-primary), .4); font: 700 17px Fredoka, sans-serif; color: inherit; background: transparent; cursor: pointer; }
.day.on { background: rgb(var(--v-theme-primary)); color: rgb(var(--v-theme-on-primary)); border-color: transparent; }
</style>

<script setup>
// Private body measurements: write down any of them on a day, and see each one over time.
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { api, parseYmd } from '../api'
import { bloop } from '../fun'
import MeasureChart from '../components/MeasureChart.vue'

const kinds = ref([])
const today = ref('')
const day = ref('')
const values = reactive({})
const error = ref('')
const saved = ref(false)
const busy = ref(false)
const more = ref(false)
const listFor = ref(null)
const KEY = 'tape-unit'
const inches = ref(localStorage.getItem(KEY) === 'in')
watch(inches, (v) => {
  localStorage.setItem(KEY, v ? 'in' : 'cm')
  fill()
})

const FIRST = ['weight', 'waist', 'hips', 'chest', 'upper_arm', 'thigh']
const TIPS = {
  weight: 'Same time of day, same scale', waist: 'Level with your belly button', hips: 'Around the widest part',
  chest: 'Around the fullest part', shoulders: 'Around the widest part', neck: 'Just below the middle',
  upper_arm: 'Halfway, shoulder to elbow', forearm: 'Around the widest part', thigh: 'Halfway, hip to knee',
  calf: 'Around the widest part', body_fat: 'From a smart scale or calipers',
}
// stored in cm; people who use an inch tape see and type inches
const tape = (k) => k.unit === 'cm' && inches.value
const unitOf = (k) => (tape(k) ? 'in' : k.unit)
const show = (k, v) => (tape(k) ? Math.round((v / 2.54) * 10) / 10 : v)
const onDay = (k) => k.history.find((x) => x.day === day.value)

function fill() {
  for (const k of kinds.value) values[k.key] = onDay(k) ? show(k, onDay(k).value) : null
}
async function load() {
  const r = await api('/me/measurements')
  kinds.value = r.kinds
  today.value = r.today
  day.value ||= r.today
  fill()
}
onMounted(() => load().catch((e) => (error.value = e.message)))
watch(day, fill)

const fields = computed(() => kinds.value.filter((k) => more.value || FIRST.includes(k.key) || k.history.length))
const charts = computed(() => kinds.value.filter((k) => k.history.length).map((k) => ({
  key: k.key, label: k.label, u: unitOf(k), points: k.history.map((x) => ({ day: x.day, value: show(k, x.value) })),
})))
const dateText = (d) => parseYmd(d).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
function change(c) {
  if (c.points.length < 2) return `${dateText(c.points[0].day)}. Add another in a week or two to see a line.`
  const diff = Math.round((c.points.at(-1).value - c.points[0].value) * 10) / 10
  return `${diff > 0 ? '+' : diff < 0 ? '−' : ''}${Math.abs(diff)} ${c.u} since ${dateText(c.points[0].day)}`
}

async function save() {
  error.value = ''
  const body = {}
  for (const k of kinds.value) {
    const raw = values[k.key]
    const now = raw === '' || raw === null || raw === undefined ? null : Number(raw)
    const had = onDay(k)
    if (now === (had ? show(k, had.value) : null)) continue // not touched
    body[k.key] = now === null ? null : tape(k) ? now * 2.54 : now
  }
  if (!day.value || !Object.keys(body).length) return
  busy.value = true
  try {
    await api('/me/measurements/' + day.value, { method: 'PUT', body: { values: body } })
    bloop(5)
    saved.value = true
    setTimeout(() => (saved.value = false), 1800)
    await load()
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

const listed = computed(() => charts.value.find((c) => c.key === listFor.value))
async function remove(key, d) {
  try {
    await api('/me/measurements/' + d, { method: 'PUT', body: { values: { [key]: null } } })
    await load()
  } catch (e) {
    error.value = e.message
    listFor.value = null
  }
}
</script>

<template>
  <section class="band">
    <v-container class="narrow">
      <v-btn variant="text" prepend-icon="mdi-arrow-left" class="px-0 mb-1" to="/" color="white">Today</v-btn>
      <h1 class="fun-title">My measurements</h1>
      <p class="mb-0"><v-icon icon="mdi-lock" size="16" /> Only you can see these. No scores, no races, just your own story.</p>
    </v-container>
  </section>

  <v-container v-if="today" class="lift narrow d-grid">
    <v-card class="chunky pa-5" elevation="0">
      <div class="d-flex ga-3 align-center mb-4">
        <v-text-field v-model="day" type="date" label="Date" :max="today" hide-details />
        <v-btn-toggle v-model="inches" density="comfortable" rounded="pill" color="primary" mandatory variant="outlined" aria-label="Tape unit">
          <v-btn :value="false" size="small">cm</v-btn><v-btn :value="true" size="small">in</v-btn>
        </v-btn-toggle>
      </div>
      <form @submit.prevent="save">
        <div class="fields">
          <v-text-field v-for="k in fields" :key="k.key" v-model="values[k.key]" type="number" step="any" min="0" inputmode="decimal" :label="k.label" :suffix="unitOf(k)"
            :placeholder="k.history.length ? String(show(k, k.history.at(-1).value)) : ''" :hint="TIPS[k.key]" persistent-hint />
        </div>
        <v-btn v-if="!more" variant="text" size="small" prepend-icon="mdi-plus" class="mt-2" @click="more = true">More places</v-btn>
        <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mt-3">{{ error }}</v-alert>
        <v-btn type="submit" block size="large" :color="saved ? 'success' : 'secondary'" class="mt-4" :loading="busy" :prepend-icon="saved ? 'mdi-check' : undefined">{{ saved ? 'Saved' : 'Save' }}</v-btn>
      </form>
      <p class="text-caption text-medium-emphasis mt-3 mb-0">Fill in only what you measured. Bodies go up and down from day to day, so once every week or two is plenty.</p>
    </v-card>

    <v-card v-for="c in charts" :key="c.key" class="chunky pa-5" elevation="0">
      <div class="d-flex align-center">
        <div>
          <div class="font-weight-bold">{{ c.label }}</div>
          <div class="now">{{ c.points.at(-1).value }} <small>{{ c.u }}</small></div>
        </div>
        <v-spacer />
        <v-btn size="small" variant="text" @click="listFor = c.key">All entries</v-btn>
      </div>
      <p class="text-body-2 text-medium-emphasis" :class="c.points.length > 1 ? 'mb-5' : 'mb-0'">{{ change(c) }}</p>
      <MeasureChart v-if="c.points.length > 1" :points="c.points" :unit="c.u" :label="c.label" />
    </v-card>
  </v-container>
  <v-container v-else-if="error" class="lift narrow"><v-alert type="error" variant="tonal" rounded="lg">{{ error }}</v-alert></v-container>

  <v-dialog :model-value="!!listed" max-width="420" scrollable @update:model-value="listFor = null">
    <v-card v-if="listed" class="pa-5">
      <h2 class="fun-title mb-2">{{ listed.label }}</h2>
      <v-table density="compact">
        <thead><tr><th>Date</th><th>{{ listed.u }}</th><th><span class="sr">Remove</span></th></tr></thead>
        <tbody>
          <tr v-for="p in [...listed.points].reverse()" :key="p.day">
            <td>{{ dateText(p.day) }}</td><td><b>{{ p.value }}</b></td>
            <td class="text-right"><v-btn icon="mdi-delete-outline" size="small" variant="text" :aria-label="`Remove ${dateText(p.day)}`" @click="remove(listed.key, p.day)" /></td>
          </tr>
        </tbody>
      </v-table>
      <v-btn variant="text" block class="mt-3" @click="listFor = null">Close</v-btn>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.narrow { max-width: 640px; }
.d-grid { display: grid; gap: 18px; grid-template-columns: minmax(0, 1fr); }
.fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 14px 12px; }
.now { font: 700 30px/1.2 Fredoka, sans-serif; }
.now small { font-size: 16px; font-weight: 500; }
.sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
</style>

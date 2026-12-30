<script setup>
// Scan packaged food: point the camera at the barcode, or take a photo of it, or type the numbers. Then say how much.
// Pictures stay on the phone. Only the number is looked up.
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { api } from '../api'
import { readPhoto, readVideo, validCode } from '../barcode'

const open = defineModel({ type: Boolean })
const emit = defineEmits(['add']) // one counted item, like the food counter gives

const video = ref(null)
const photo = ref(null)
const live = ref(false)
const noCamera = ref(false)
const typed = ref('')
const busy = ref(false)
const error = ref('')
const food = ref(null)
const grams = ref(100)
let stream = null
let timer = null
let turn = 0 // a camera that starts after the window closed must stop again

async function start() {
  stop()
  const mine = ++turn
  error.value = ''
  noCamera.value = false
  try {
    const s = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: 'environment', width: { ideal: 1280 }, height: { ideal: 720 } } })
    if (mine !== turn || !video.value) return s.getTracks().forEach((t) => t.stop())
    stream = s
    video.value.srcObject = s
    await video.value.play()
    live.value = true
    watchCamera(mine)
  } catch {
    if (mine !== turn) return
    stop()
    noCamera.value = true // not allowed, no camera, or an older version of the app: a photo or typing still works
  }
}
function stop() {
  turn++
  clearTimeout(timer)
  stream?.getTracks().forEach((t) => t.stop())
  stream = null
  live.value = false
}
let seen = null
function watchCamera(mine) {
  timer = setTimeout(async () => {
    const code = await readVideo(video.value).catch(() => null)
    if (mine !== turn) return
    if (code && code === seen) return find(code) // the same number twice, so a blurry frame can't pick the wrong food
    seen = code || seen
    watchCamera(mine)
  }, 160)
}

async function onPhoto(ev) {
  const file = ev.target.files?.[0]
  ev.target.value = ''
  if (!file) return
  error.value = ''
  busy.value = true
  const code = await readPhoto(file)
  busy.value = false
  if (code) await find(code)
  else error.value = "I couldn't read a barcode there. Hold the phone closer and steady, or type the numbers."
}

async function find(code) {
  stop()
  busy.value = true
  error.value = ''
  typed.value = code
  try {
    const f = await api('/me/food/barcode/' + code)
    food.value = f
    grams.value = f.serving || (f.pack && f.pack <= 100 ? f.pack : 100)
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
const clean = computed(() => typed.value.replace(/\D/g, ''))

const sizes = computed(() => {
  const f = food.value
  const list = [f.serving && { g: f.serving, t: `1 serving (${f.serving} ${f.unit})` }, { g: 100, t: `100 ${f.unit}` }, f.pack && { g: f.pack, t: `Whole pack (${f.pack} ${f.unit})` }]
  return list.filter((x, i) => x && x.g <= 2000 && list.findIndex((y) => y && y.g === x.g) === i)
})
const amount = computed(() => Math.min(2000, Number(grams.value) || 0))
const part = (key) => Math.round(food.value.per100[key] * amount.value) / 100
const NAMES = { calories: 'calories', protein_g: 'protein', carbs_g: 'carbs', fat_g: 'fat', fiber_g: 'fibre' }
const missing = computed(() => food.value.missing.map((k) => NAMES[k]).join(', '))

function add() {
  const f = food.value
  emit('add', {
    name: f.name, amount: `${amount.value} ${f.unit}`, calories: Math.round(part('calories')),
    ...Object.fromEntries(['protein_g', 'carbs_g', 'fat_g', 'fiber_g'].map((k) => [k, Math.round(part(k) * 10) / 10])),
  })
  open.value = false
}
function again() {
  food.value = null
  typed.value = ''
  seen = null
  start()
}
const shown = () => again()
watch(open, (v) => !v && stop())
onBeforeUnmount(stop)
</script>

<template>
  <v-dialog v-model="open" max-width="460" scrollable @after-enter="shown">
    <v-card class="pa-5">
      <v-card-text class="pa-0">
        <template v-if="!food">
          <h2 class="fun-title mb-1">Scan a barcode</h2>
          <p class="text-body-2 text-medium-emphasis mb-3">{{ noCamera ? 'The live camera is off. Take a photo of the barcode, or type its numbers.' : 'Hold the lines inside the frame.' }}</p>
          <div v-show="!noCamera" class="view">
            <video ref="video" muted playsinline aria-label="Camera" />
            <div class="aim" :class="{ live }" aria-hidden="true" />
            <v-progress-circular v-if="!live || busy" indeterminate color="white" class="wait" />
          </div>
          <v-btn block variant="tonal" color="primary" prepend-icon="mdi-camera" class="mt-3" :loading="busy" @click="photo.click()">Take a photo instead</v-btn>
          <input ref="photo" type="file" accept="image/*" capture="environment" hidden @change="onPhoto" />
          <form class="d-flex ga-2 mt-3" @submit.prevent="validCode(clean) ? find(clean) : (error = 'That isn\'t a complete barcode. Check the numbers under the lines.')">
            <v-text-field v-model="typed" label="Or type the numbers" inputmode="numeric" maxlength="20" hide-details />
            <v-btn type="submit" color="secondary" height="48" :disabled="clean.length < 8" :loading="busy">Find</v-btn>
          </form>
        </template>

        <template v-else>
          <h2 class="fun-title mb-1 name">{{ food.name }}</h2>
          <p class="text-body-2 text-medium-emphasis mb-3">How much did you have?</p>
          <div class="d-flex flex-wrap ga-2 mb-3">
            <v-chip v-for="s in sizes" :key="s.g" :color="amount === s.g ? 'primary' : undefined" :variant="amount === s.g ? 'flat' : 'outlined'" @click="grams = s.g">{{ s.t }}</v-chip>
          </div>
          <v-text-field v-model="grams" type="number" inputmode="decimal" min="1" max="2000" label="Amount" :suffix="food.unit" hide-details />
          <div class="sum mt-4 pa-3">
            <span class="fun-title text-h5 text-secondary">{{ Math.round(part('calories')) }} kcal</span>
            <div class="text-body-2">Protein {{ part('protein_g').toFixed(1) }} g · Carbs {{ part('carbs_g').toFixed(1) }} g · Fat {{ part('fat_g').toFixed(1) }} g · Fibre {{ part('fiber_g').toFixed(1) }} g</div>
          </div>
          <p v-if="missing" class="text-body-2 mt-3 mb-0">The database doesn't list its {{ missing }}, so that counts as 0.</p>
          <p class="text-caption text-medium-emphasis mt-3 mb-0">Data from <a href="https://world.openfoodfacts.org" target="_blank" rel="noopener">Open Food Facts</a>, which anyone can edit. If it looks wrong, trust the label.</p>
        </template>
        <v-alert v-if="error" type="warning" variant="tonal" density="compact" rounded="lg" class="mt-3">{{ error }}
          <template v-if="!food && !live && !noCamera && !busy" #append><v-btn size="small" variant="text" @click="again">Scan again</v-btn></template>
        </v-alert>
      </v-card-text>
      <div class="d-flex mt-4">
        <v-btn variant="text" @click="food ? again() : (open = false)">{{ food ? 'Scan another' : 'Cancel' }}</v-btn>
        <v-spacer />
        <v-btn v-if="food" color="secondary" variant="flat" :disabled="amount < 1" @click="add">Use this</v-btn>
      </div>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.view { position: relative; aspect-ratio: 4 / 3; border-radius: 16px; overflow: hidden; background: #0b2533; }
.view video { width: 100%; height: 100%; object-fit: cover; display: block; }
.aim { position: absolute; inset: 28% 8%; border: 3px solid rgba(255, 255, 255, .6); border-radius: 14px; }
.aim.live { border-color: #ffb703; }
.wait { position: absolute; inset: 0; margin: auto; }
.name { overflow-wrap: anywhere; }
.sum { background: rgb(var(--v-theme-surface-variant)); border-radius: 16px; }
.sum + p a, p a { color: inherit; font-weight: 800; }
</style>

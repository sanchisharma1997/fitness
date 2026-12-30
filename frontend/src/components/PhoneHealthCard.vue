<script setup>
// The phone app only: bring steps and workouts in from Health Connect or Apple Health, so nobody has to type them.
// It says exactly what's read before the phone's own permission screen opens. With "gentle" it's only an offer.
import { computed, onMounted, ref } from 'vue'
import { checkHealth, connectHealth, disconnectHealth, health, healthName, openHealthSettings, platform, syncHealth } from '../phone'
import { clockTime } from '../clock'

const props = defineProps({ gentle: Boolean })
const KEY = 'fs-no-health-offer'
const away = ref(localStorage.getItem(KEY) === '1')
const explain = ref(false)
const show = computed(() => health.state !== 'unknown' && (!props.gentle || (!away.value && health.state === 'off')))
onMounted(() => health.state === 'unknown' && checkHealth())
function putAway() {
  away.value = true
  localStorage.setItem(KEY, '1')
}
async function yes() {
  explain.value = false
  await connectHealth()
}
const iPhone = platform === 'ios'
</script>

<template>
  <v-card v-if="show" class="chunky pa-5" elevation="0">
    <div class="d-flex align-center ga-3">
      <span class="emo" aria-hidden="true">👟</span>
      <h2 class="fun-title flex-grow-1">Steps &amp; workouts</h2>
      <v-chip v-if="health.state === 'on'" color="success" variant="tonal" size="small" prepend-icon="mdi-check">Connected</v-chip>
    </div>

    <template v-if="health.state === 'none'">
      <p class="text-body-2 text-medium-emphasis mt-1 mb-0">
        <template v-if="iPhone">This device doesn't have Apple Health, so there are no steps to bring in.</template>
        <template v-else>This phone doesn't have Health Connect yet. It comes with Android 14 and newer; on older phones, get "Health Connect" from the Play Store, then come back here.</template>
      </p>
    </template>

    <template v-else-if="health.state === 'off'">
      <p class="text-body-2 text-medium-emphasis mt-1 mb-0">
        Bring in the steps and workouts your phone or watch already counts, so you don't have to type them.
      </p>
      <div class="d-flex flex-wrap ga-2 mt-3">
        <v-btn color="secondary" :loading="health.busy" prepend-icon="mdi-link-variant" @click="explain = true">Connect {{ healthName }}</v-btn>
        <v-btn v-if="gentle" variant="text" @click="putAway">Not now</v-btn>
      </div>
    </template>

    <template v-else>
      <p class="text-body-2 text-medium-emphasis mt-1 mb-0">
        Your steps and workouts come in each time you open the app.
        <template v-if="health.last">Last checked at {{ clockTime(health.last.at) }}<template v-if="health.last.steps !== null">: {{ health.last.steps.toLocaleString() }} steps today</template>.</template>
      </p>
      <div class="d-flex flex-wrap ga-2 mt-3">
        <v-btn variant="tonal" color="secondary" :loading="health.busy" prepend-icon="mdi-refresh" @click="syncHealth">Check now</v-btn>
        <v-btn v-if="!iPhone" variant="text" prepend-icon="mdi-cog-outline" @click="openHealthSettings">Health Connect settings</v-btn>
        <v-btn variant="text" @click="disconnectHealth">Stop</v-btn>
      </div>
      <p v-if="health.noDistance" class="text-body-2 mt-3 mb-0">Runs and rides come in without their distance. <a href="#" @click.prevent="explain = true">Allow distance too</a></p>
    </template>
    <details v-if="health.state !== 'none'" class="watch mt-3">
      <summary>Do you wear a watch?</summary>
      <ol v-if="iPhone">
        <li>An Apple Watch needs nothing: its workouts are in Apple Health already.</li>
        <li>For another watch, open its app (like Garmin Connect) and turn on sharing with Apple Health.</li>
        <li>Come back here and tap Check now.</li>
      </ol>
      <ol v-else>
        <li>Open your watch's own app on this phone, like Samsung Health, Garmin Connect, Mi Fitness, Oura or Strava.</li>
        <li>Look for <b>Health Connect</b> in its settings and let it share exercise, distance and steps.</li>
        <li>Come back here and tap {{ health.state === 'on' ? 'Check now' : 'Connect' }}. New workouts then come in by themselves.</li>
      </ol>
    </details>
    <v-alert v-if="health.error" type="warning" variant="tonal" density="compact" rounded="lg" class="mt-3">{{ health.error }}</v-alert>

    <v-dialog v-model="explain" max-width="440">
      <v-card class="pa-6" rounded="xl">
        <h2 class="fun-title mb-3">What the app reads</h2>
        <ul class="what">
          <li><b>Steps</b>: how many you took each hour, for the last week.</li>
          <li><b>Exercise sessions</b>: what kind of workout, when it started and ended, and how far you went.</li>
        </ul>
        <p class="text-body-2 mb-2">It only reads. It never writes anything to {{ healthName }}, and it doesn't read anything else, like your heart rate, weight or sleep.</p>
        <p class="text-body-2 mb-2">Your steps and workouts are private, like everything you log. Your groups never see them, only how many of your daily goals you met and your streak.</p>
        <p class="text-body-2 mb-4">If you typed in more steps than your phone counted, your number stays. A workout you typed already isn't added twice. <RouterLink to="/privacy">Privacy</RouterLink></p>
        <div class="d-flex ga-2 justify-end">
          <v-btn variant="text" @click="explain = false">Not now</v-btn>
          <v-btn color="secondary" @click="yes">Continue</v-btn>
        </div>
      </v-card>
    </v-dialog>
  </v-card>
</template>

<style scoped>
.emo { font-size: 26px; }
.watch summary { cursor: pointer; font-weight: 800; min-height: 32px; }
.watch ol { padding-left: 1.3em; margin: 4px 0 0; font-size: 15px; }
.watch li { margin-bottom: 4px; }
.what { padding-left: 1.2em; margin: 0 0 12px; }
.what li { margin-bottom: 6px; }
</style>

<script setup>
// Turn notifications on or off for this device. With "gentle" it only shows up as an offer, and can be put away.
import { computed, ref } from 'vue'
import { push, turnOff, turnOn } from '../push'
import { inApp, platform } from '../phone'

const props = defineProps({ gentle: Boolean })
const KEY = 'wiggle-no-notify-offer'
const away = ref(localStorage.getItem(KEY) === '1')
const show = computed(() => !props.gentle || (!away.value && ['off', 'install'].includes(push.state)))
function putAway() {
  away.value = true
  localStorage.setItem(KEY, '1')
}
const WORDS = {
  off: 'Get a notification when someone writes to you or your group, even when the app is closed.',
  on: 'On for this device. You can mute a single chat from its menu.',
  blocked: "Your browser is blocking them. Open this site's settings in your browser, allow notifications, then come back.",
  install: 'On an iPhone or iPad, first add the app to your Home Screen: tap Share, then "Add to Home Screen". Open it from there and turn notifications on here.',
  none: "This browser can't show notifications from websites. Try Chrome, Edge, Firefox or Safari.",
}
if (inApp) WORDS.blocked = `They're switched off for this app. Open your phone's Settings, then ${platform === 'ios' ? '' : 'Apps, '}Fitness Squad, Notifications, and allow them.`
</script>

<template>
  <v-card v-if="show" class="chunky pa-5" elevation="0">
    <div class="d-flex align-center ga-3">
      <span class="bell" :class="{ on: push.state === 'on' }" aria-hidden="true">🔔</span>
      <h2 class="fun-title flex-grow-1">Notifications</h2>
      <v-switch v-if="!gentle && ['on', 'off'].includes(push.state)" :model-value="push.state === 'on'" color="secondary" inset hide-details :loading="push.busy" :disabled="push.busy" aria-label="Notifications on this device" @update:model-value="(v) => (v ? turnOn() : turnOff())" />
    </div>
    <p class="text-body-2 text-medium-emphasis mt-1 mb-0">{{ WORDS[push.state] }}</p>
    <v-alert v-if="push.error" type="error" variant="tonal" density="compact" rounded="lg" class="mt-3">{{ push.error }}</v-alert>
    <div v-if="gentle" class="d-flex ga-2 mt-3">
      <v-btn v-if="push.state === 'off'" color="secondary" :loading="push.busy" @click="turnOn">Turn on</v-btn>
      <v-btn variant="text" @click="putAway">{{ push.state === 'off' ? 'Not now' : 'Got it' }}</v-btn>
    </div>
  </v-card>
</template>

<style scoped>
.bell { font-size: 26px; filter: grayscale(1); }
.bell.on { filter: none; animation: ring 1s ease-in-out; transform-origin: top center; }
@keyframes ring { 20%, 60% { transform: rotate(16deg); } 40%, 80% { transform: rotate(-16deg); } }
</style>

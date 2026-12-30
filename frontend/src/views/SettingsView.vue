<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useTheme } from 'vuetify'
import { api, session, setUser, logout } from '../api'
import NotifyCard from '../components/NotifyCard.vue'
import PhoneHealthCard from '../components/PhoneHealthCard.vue'
import { inApp } from '../phone'
import { soundOn, toggleSound } from '../fun'
import { push } from '../push'
import { keepZone, phoneZone, sameClock, zoneCity } from '../clock'

const router = useRouter()
const theme = useTheme()
const form = reactive({})
const saving = ref(false)
const snack = reactive({ show: false, text: '', color: 'success' })
const COLORS = ['#1aa7ec', '#ff6b4a', '#7b61ff', '#ffb703', '#06b6a4', '#e84393', '#3d5afe', '#f77f00']
const EVERY = [1, 2, 3, 4, 6]
const hourLabel = (h) => (h === 0 || h === 24 ? 'Midnight' : h === 12 ? 'Noon' : h < 12 ? `${h} am` : `${h - 12} pm`)
const fromHours = Array.from({ length: 24 }, (_, h) => ({ value: h, title: hourLabel(h) }))
const toHours = Array.from({ length: 24 }, (_, h) => ({ value: h + 1, title: hourLabel(h + 1) }))
let known = []
try {
  known = Intl.supportedValuesOf('timeZone')
} catch { /* an older browser: offer the phone's zone */ }
const zones = computed(() => [...new Set([...known, phoneZone, 'UTC', form.timezone].filter(Boolean))].sort().map((z) => ({ value: z, title: z.replace(/_/g, ' ') })))
async function saveZone(zone) {
  if (!zone) return (form.timezone = session.user.timezone) // cleared by mistake
  await save({ timezone: zone })
  if (!sameClock(session.user.timezone, phoneZone)) keepZone() // chosen on purpose, so don't ask again
}

onMounted(async () => {
  const me = await api('/me')
  setUser(me.user)
  Object.assign(form, me.user)
})

const remindersPerDay = computed(() =>
  form.reminders_on ? Math.max(1, Math.ceil((form.remind_to_hour - form.remind_from_hour) / form.remind_every_hours)) : 0
)

async function save(fields) {
  saving.value = true
  try {
    const user = await api('/me', { method: 'PATCH', body: fields })
    setUser(user)
    Object.assign(form, user)
    toast('Saved')
  } catch (e) {
    toast(e.message, 'error')
    Object.assign(form, session.user)
  } finally {
    saving.value = false
  }
}
const saveReminders = () =>
  save({
    reminders_on: form.reminders_on, remind_every_hours: form.remind_every_hours,
    remind_from_hour: form.remind_from_hour, remind_to_hour: form.remind_to_hour,
  })
async function testReminder() {
  try {
    const r = await api('/me/test-reminder', { method: 'POST' })
    toast(r.sent ? (r.phone ? 'Sent to your phone!' : `Sent! Check ${form.email}`) : "Couldn't send one right now", r.sent ? 'success' : 'warning')
  } catch (e) {
    toast(e.message, 'error')
  }
}
function toast(text, color = 'success') {
  Object.assign(snack, { show: true, text, color })
}
const night = computed(() => theme.global.current.value.dark)
const flipTheme = () => (theme.global.name.value = night.value ? 'pond' : 'pondNight')
function bye() {
  logout()
  router.push('/login')
}
</script>

<template>
  <section class="band">
    <v-container class="narrow d-flex align-center ga-4">
      <v-avatar size="64" :color="form.color || 'secondary'">
        <v-img v-if="form.picture" :src="form.picture" referrerpolicy="no-referrer" />
        <span v-else class="fun-title text-h4 text-white">{{ form.name?.[0]?.toUpperCase() }}</span>
      </v-avatar>
      <div>
        <h1 class="fun-title mb-0">{{ form.name || 'Me' }}</h1>
        <p class="mb-0">{{ form.email }}</p>
      </div>
    </v-container>
  </section>

  <v-container v-if="form.id" class="lift narrow d-grid">
    <!-- me -->
    <v-card class="chunky pa-5" elevation="0">
      <h2 class="fun-title mb-3">My goal</h2>
      <form @submit.prevent="save({ name: form.name })" class="d-flex ga-2 align-start mb-2">
        <v-text-field id="my-name" v-model="form.name" label="Name your groups see" maxlength="80" hide-details class="flex-grow-1" />
        <v-btn type="submit" variant="tonal" height="48">Save</v-btn>
      </form>
      <p class="font-weight-bold mt-5 mb-0">Glasses a day: <span class="text-secondary text-h5 fun-title">{{ form.daily_target }}</span>
        <span class="text-medium-emphasis text-body-2"> ({{ (form.daily_target * 0.25).toFixed(2).replace(/\.?0+$/, '') }} L)</span></p>
      <v-slider v-model="form.daily_target" :min="4" :max="16" :step="1" color="secondary" show-ticks="always" tick-size="3" hide-details class="mt-1" @end="save({ daily_target: form.daily_target })" />
      <p class="font-weight-bold mt-5 mb-2">My colour</p>
      <div class="d-flex flex-wrap ga-2">
        <button v-for="c in COLORS" :key="c" class="swatch" :class="{ on: form.color === c }" :style="{ background: c }" :aria-label="`Use colour ${c}`" @click="save({ color: c })">
          <v-icon v-if="form.color === c" icon="mdi-check" color="white" />
        </button>
      </div>
    </v-card>

    <v-card class="chunky pa-5" elevation="0">
      <h2 class="fun-title mb-1">My time zone</h2>
      <p class="text-medium-emphasis text-body-2 mb-4">Your day, streak and reminders follow this clock.</p>
      <v-autocomplete id="timezone" v-model="form.timezone" :items="zones" label="Time zone" hide-details @update:model-value="saveZone" />
      <v-btn v-if="form.timezone && !sameClock(form.timezone, phoneZone)" variant="tonal" color="secondary" size="small" class="mt-3" prepend-icon="mdi-cellphone" @click="saveZone(phoneZone)">Use my phone's: {{ zoneCity(phoneZone) }}</v-btn>
    </v-card>

    <NotifyCard />

    <PhoneHealthCard v-if="inApp" />

    <!-- reminders -->
    <v-card class="chunky pa-5" elevation="0">
      <div class="d-flex align-center">
        <h2 class="fun-title">Sip reminders</h2>
        <v-spacer />
        <v-switch id="reminders-on" v-model="form.reminders_on" color="secondary" inset hide-details aria-label="Turn email reminders on or off" @update:model-value="saveReminders" />
      </div>
      <p class="text-medium-emphasis text-body-2">
        <template v-if="inApp && push.state === 'on'">We'll send a notification to this phone with a water fact. They stop for the day once you hit your goal.</template>
        <template v-else>We'll email you a nudge with a water-fact flashcard. They stop for the day once you hit your goal.</template>
      </p>
      <v-expand-transition>
        <div v-if="form.reminders_on">
          <p class="font-weight-bold mt-4 mb-2">How often?</p>
          <v-chip-group v-model="form.remind_every_hours" mandatory selected-class="bg-secondary" @update:model-value="saveReminders">
            <v-chip v-for="h in EVERY" :key="h" :value="h" variant="outlined" filter>Every {{ h === 1 ? 'hour' : h + ' hours' }}</v-chip>
          </v-chip-group>
          <div class="d-flex ga-3 mt-3">
            <v-select id="remind-from" v-model="form.remind_from_hour" :items="fromHours" label="From" hide-details @update:model-value="saveReminders" />
            <v-select id="remind-to" v-model="form.remind_to_hour" :items="toHours" label="Until" hide-details @update:model-value="saveReminders" />
          </div>
          <v-alert type="info" variant="tonal" rounded="lg" class="mt-4" icon="mdi-email-fast-outline" density="compact">
            Up to {{ remindersPerDay }} email{{ remindersPerDay === 1 ? '' : 's' }} a day, {{ hourLabel(form.remind_from_hour) }}–{{ hourLabel(form.remind_to_hour) }}.
          </v-alert>
          <v-btn class="mt-3" variant="tonal" color="secondary" prepend-icon="mdi-send" @click="testReminder">Send me one now</v-btn>
        </div>
      </v-expand-transition>
    </v-card>

    <!-- fun stuff -->
    <v-card class="chunky" elevation="0">
      <v-list class="bg-transparent">
        <v-list-item to="/badges" prepend-icon="mdi-medal-outline" title="My badges" subtitle="What you've earned, and which ones groups see" append-icon="mdi-chevron-right" />
        <v-list-item to="/groups" prepend-icon="mdi-account-plus-outline" title="Invite friends" subtitle="Your link and QR code are in Groups" append-icon="mdi-chevron-right" />
        <v-list-item to="/health/setup" prepend-icon="mdi-human-handsup" title="My body &amp; habits" subtitle="Only you can see this" append-icon="mdi-chevron-right" />
        <v-list-item :prepend-icon="soundOn ? 'mdi-volume-high' : 'mdi-volume-off'" title="Sip sounds" @click="toggleSound">
          <template #append><v-switch :model-value="soundOn" color="secondary" inset hide-details readonly /></template>
        </v-list-item>
        <v-list-item :prepend-icon="night ? 'mdi-weather-night' : 'mdi-white-balance-sunny'" title="Night swim (dark mode)" @click="flipTheme">
          <template #append><v-switch :model-value="night" color="secondary" inset hide-details readonly /></template>
        </v-list-item>
        <v-list-item v-if="session.user?.role === 'admin'" to="/admin" prepend-icon="mdi-crown-outline" title="Admin: everyone using the app" append-icon="mdi-chevron-right" />
        <v-list-item to="/privacy" prepend-icon="mdi-shield-lock-outline" title="Privacy" append-icon="mdi-chevron-right" />
        <v-list-item prepend-icon="mdi-logout" title="Sign out" @click="bye" />
        <v-list-item to="/delete-account" prepend-icon="mdi-account-remove-outline" title="Delete my account" subtitle="Remove everything you've logged" append-icon="mdi-chevron-right" />
      </v-list>
    </v-card>
  </v-container>

  <v-snackbar v-model="snack.show" :color="snack.color" timeout="2000" rounded="pill" location="top"><b>{{ snack.text }}</b></v-snackbar>
</template>

<style scoped>
.narrow { max-width: 640px; }
.d-grid { display: grid; gap: 18px; grid-template-columns: minmax(0, 1fr); }
.swatch { width: 44px; height: 44px; border-radius: 50%; border: 3px solid transparent; cursor: pointer; display: grid; place-items: center; transition: transform .12s; }
.swatch:hover { transform: scale(1.1); }
.swatch.on { border-color: rgb(var(--v-theme-on-surface)); }
</style>

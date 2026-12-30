<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, saveSession } from '../api'
import { APP_NAME } from '../brand'
import { phoneZone } from '../clock'
import WiggleDrop from '../components/WiggleDrop.vue'
import { inApp, inviteIn, phoneGoogleSignIn } from '../phone'

const route = useRoute()
const router = useRouter()
const error = ref('')
const busy = ref(false)
const cfg = ref(null)
const gbtn = ref(null)
const dev = ref({ email: '', name: '' })
const link = computed(() => String(route.query.next || '').match(/^\/(join|invite)\/([\w-]+)/) || [])
const linkKind = computed(() => link.value[1])
const joinToken = computed(() => link.value[2] || null)
// The link got lost on the way here, for instance after installing the app: paste it (or the whole message with it)
const pasting = ref(false)
const pasted = ref('')
function usePasted() {
  const next = inviteIn(pasted.value)
  if (!next) return (error.value = "That doesn't look like an invite link. It has /invite/ or /join/ in it.")
  error.value = ''
  pasting.value = false
  router.replace({ path: '/login', query: { next } })
}
const SQUAD = ['#ffb703', '#06b6a4', '#ffffff', '#e84393', '#7b61ff'] // the line-up, captain in the middle
const HABITS = [
  { e: '🏋️', title: 'Train', text: '70 workouts, from gym and running to cricket nets, team sports and yoga. Go easy, regular or hardcore.' },
  { e: '🥗', title: 'Fuel', text: 'Tap a glass when you drink. Type, say or snap what you ate, and the protein and fibre get counted.' },
  { e: '🛌', title: 'Recover', text: 'Log your sleep and plan rest days. They count too, because that is when you get stronger.' },
  { e: '👑', title: 'Win together', text: 'Keep the squad streak alive, take on a challenge like 75 Hard, and race for the weekly crown.' },
]

async function finish(path, body) {
  error.value = ''
  busy.value = true
  try {
    const { token, user } = await api(path, { method: 'POST', body: { ...body, join_token: joinToken.value, timezone: phoneZone } })
    saveSession(token, user)
    const next = linkKind.value === 'invite' ? '/' : String(route.query.next || '/')
    // First time here? Start with a little about them, then carry on to where they were going.
    const me = await api('/me').catch(() => null)
    if (me && !me.has_health_profile) return router.replace({ path: '/health/setup', query: { first: '1', ...(next !== '/' ? { next } : {}) } })
    router.replace(next)
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}

function loadGoogle() {
  return new Promise((resolve, reject) => {
    if (window.google?.accounts?.id) return resolve()
    const s = document.createElement('script')
    s.src = 'https://accounts.google.com/gsi/client'
    s.async = true
    s.onload = resolve
    s.onerror = () => reject(new Error("Couldn't reach Google — check your connection"))
    document.head.appendChild(s)
  })
}

// In the phone app Google doesn't allow its web button, so the phone's own account picker is used instead.
async function phoneSignIn() {
  error.value = ''
  try {
    const credential = await phoneGoogleSignIn(cfg.value)
    if (credential) await finish('/auth/google', { credential })
  } catch (e) {
    error.value = e.message
  }
}

onMounted(async () => {
  try {
    cfg.value = await api('/config')
    if (cfg.value.google_client_id && !inApp) {
      await loadGoogle()
      google.accounts.id.initialize({
        client_id: cfg.value.google_client_id,
        callback: (r) => finish('/auth/google', { credential: r.credential }),
        ux_mode: 'popup',
      })
      google.accounts.id.renderButton(gbtn.value, {
        theme: 'filled_blue', size: 'large', shape: 'pill', text: 'continue_with', width: 280,
      })
    }
  } catch (e) {
    error.value = e.message
  }
})
</script>

<template>
  <section class="band hero">
    <v-container class="grid">
      <div>
        <div class="d-flex align-center ga-3 mb-3">
          <WiggleDrop :size="56" color="#fff" />
          <span class="brand">{{ APP_NAME }}</span>
        </div>
        <h1 class="fun-title">Get fit like a team.</h1>
        <p class="text-h6 font-weight-regular mb-6" style="max-width: 34em">
          Training for a match, a race, or just to feel good? Pick your goal, log your day, and
          let your squad keep you going.
        </p>
        <div class="lineup" aria-hidden="true">
          <WiggleDrop v-for="(c, i) in SQUAD" :key="c" :size="i === 2 ? 96 : i % 2 ? 78 : 62" :color="c" :style="{ animationDelay: `${i * -0.3}s` }" />
        </div>
        <div class="d-flex flex-wrap ga-2">
          <v-chip color="white" variant="flat" prepend-icon="mdi-dumbbell">Workouts</v-chip>
          <v-chip color="white" variant="flat" prepend-icon="mdi-calendar-star">Match day</v-chip>
          <v-chip color="white" variant="flat" prepend-icon="mdi-food-apple">Food &amp; water</v-chip>
          <v-chip color="white" variant="flat" prepend-icon="mdi-sleep">Sleep &amp; rest</v-chip>
          <v-chip color="accent" variant="flat" prepend-icon="mdi-fire">Streaks</v-chip>
          <v-chip color="secondary" variant="flat" prepend-icon="mdi-crown">Weekly crown</v-chip>
        </div>
      </div>

      <v-card class="auth pa-6 pt-8 chunky" elevation="0">
        <h2 class="fun-title text-center mb-2">Join your squad</h2>
        <v-alert v-if="joinToken" type="success" variant="tonal" rounded="lg" class="mb-4" icon="mdi-party-popper" density="compact">
          You've got {{ linkKind === 'join' ? 'a group invite' : 'an invite' }}! Sign in with Google to jump in.
        </v-alert>
        <p class="text-center text-medium-emphasis mb-5">
          Sign in with your Google account (Gmail). {{ APP_NAME }} is invite-only<template v-if="!joinToken">: ask a friend for their invite link</template>.
        </p>

        <div class="d-flex justify-center" style="min-height: 44px">
          <v-btn v-if="inApp && cfg?.google_client_id" color="primary" size="large" prepend-icon="mdi-google" :loading="busy" @click="phoneSignIn">Continue with Google</v-btn>
          <div v-else ref="gbtn" class="gbtn"></div>
          <v-progress-circular v-if="cfg?.google_client_id === undefined && !error" indeterminate color="primary" />
        </div>
        <v-alert v-if="cfg && !cfg.google_client_id" type="info" variant="tonal" class="mt-1" rounded="lg" density="compact" icon="mdi-google">
          The "Continue with Google" button shows up here once Google sign-in is switched on.
        </v-alert>

        <v-alert v-if="error" type="warning" variant="tonal" class="mt-4" rounded="lg" icon="mdi-lock-outline">
          {{ error }}
        </v-alert>

        <div v-if="!joinToken" class="text-center mt-4">
          <v-btn v-if="!pasting" variant="text" prepend-icon="mdi-link-variant" @click="pasting = true">I have an invite link</v-btn>
          <form v-else class="d-flex ga-2" @submit.prevent="usePasted">
            <v-text-field v-model="pasted" label="Paste your invite link" autocomplete="off" autocapitalize="off" maxlength="600" hide-details autofocus />
            <v-btn type="submit" color="secondary" height="48" :disabled="!pasted">Use it</v-btn>
          </form>
        </div>

        <v-expand-transition>
          <form v-if="cfg?.dev_login" class="mt-6" @submit.prevent="finish('/auth/dev', dev)">
            <v-divider class="mb-4" />
            <p class="text-caption text-medium-emphasis mb-3">Local test sign-in (only on your computer)</p>
            <v-text-field id="dev-email" v-model="dev.email" label="Email" type="email" required />
            <v-text-field id="dev-name" v-model="dev.name" label="Name" />
            <v-btn type="submit" color="secondary" block size="large" :loading="busy">Test sign-in</v-btn>
          </form>
        </v-expand-transition>
      </v-card>
    </v-container>
  </section>

  <v-container class="habits">
    <v-card v-for="(h, i) in HABITS" :key="h.title" class="chunky pa-5 habit" elevation="0" :style="{ '--d': i * 0.25 + 's' }">
      <span class="emo" aria-hidden="true">{{ h.e }}</span>
      <div>
        <h2 class="fun-title">{{ h.title }}</h2>
        <p class="mb-0">{{ h.text }}</p>
      </div>
    </v-card>
    <p class="private"><v-icon icon="mdi-lock" size="18" /> Your workouts, food diary, weight and body details stay private. Your groups never see them. <RouterLink to="/privacy">Privacy</RouterLink></p>
  </v-container>
</template>

<style scoped>
.hero { padding: 48px 0 110px; }
/* Google's button is a cross-origin iframe. When the page's color-scheme is dark and the
   iframe's is light, Chrome paints an opaque white backdrop behind it (white box around the
   blue pill). Matching the scheme keeps the iframe transparent. */
.gbtn { color-scheme: light; line-height: 0; }
.gbtn :deep(iframe) { color-scheme: light; }
.grid { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, .9fr); gap: 40px; align-items: center; max-width: 1180px; }
.lineup { display: flex; align-items: flex-end; gap: 6px; margin: 0 0 22px; }
.lineup .drop { flex: 0 1 auto; min-width: 0; height: auto; }
.brand { font: 700 26px Fredoka, sans-serif; }
.habits { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; max-width: 1180px; margin-top: -32px; position: relative; z-index: 1; padding-bottom: 40px; }
.habit { display: flex; flex-direction: column; gap: 10px; }
.emo { font-size: 44px; line-height: 1; display: inline-block; width: fit-content; animation: wig 1.6s ease-in-out infinite; animation-delay: var(--d); transform-origin: 50% 90%; }
.private { grid-column: 1 / -1; text-align: center; margin: 8px 0 0; }
.private a { color: inherit; font-weight: 800; }
@keyframes wig { 0%, 60%, 100% { transform: rotate(0); } 15%, 45% { transform: rotate(-10deg); } 30% { transform: rotate(10deg); } }
@media (max-width: 800px) {
  .hero { padding-top: 28px; }
  .grid { grid-template-columns: minmax(0, 1fr); gap: 28px; }
  .habits { grid-template-columns: minmax(0, 1fr); gap: 12px; }
  .habit { flex-direction: row; align-items: center; gap: 16px; }
}
</style>

<script setup>
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, saveSession } from '../api'
import WaterGlass from '../components/WaterGlass.vue'

const route = useRoute()
const router = useRouter()
const error = ref('')
const busy = ref(false)
const cfg = ref(null)
const gbtn = ref(null)
const dev = ref({ email: '', name: '' })
const joinToken = (String(route.query.next || '').match(/^\/join\/([\w-]+)/) || [])[1] || null
const demo = ref(3)
const timer = setInterval(() => (demo.value = demo.value >= 10 ? 1 : demo.value + 1), 1300)
onBeforeUnmount(() => clearInterval(timer))

async function finish(path, body) {
  error.value = ''
  busy.value = true
  try {
    const { token, user } = await api(path, { method: 'POST', body: { ...body, join_token: joinToken, timezone: Intl.DateTimeFormat().resolvedOptions().timeZone } })
    saveSession(token, user)
    if (!route.query.next) {
      // First time here? Start with the private health profile.
      const me = await api('/me').catch(() => null)
      if (me && !me.has_health_profile) return router.replace('/health/setup?first=1')
    }
    router.replace(route.query.next || '/')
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

onMounted(async () => {
  try {
    cfg.value = await api('/config')
    if (cfg.value.google_client_id) {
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
        <p class="font-weight-bold mb-2">Family water challenge</p>
        <h1 class="fun-title">Sip, splash, win the week.</h1>
        <p class="text-h6 font-weight-regular mb-6" style="max-width: 34em">
          Tap a glass every time you drink, watch it fill, and race your squad to the weekly crown.
          Herbal teas count too.
        </p>
        <div class="d-flex flex-wrap ga-2">
          <v-chip color="white" variant="flat" prepend-icon="mdi-cup-water">10 glasses a day</v-chip>
          <v-chip color="accent" variant="flat" prepend-icon="mdi-star">Gold star daily</v-chip>
          <v-chip color="secondary" variant="flat" prepend-icon="mdi-crown">Weekly crown</v-chip>
        </div>
      </div>

      <v-card class="auth pa-6 pt-14 chunky" elevation="0">
        <div class="glass-wrap"><WaterGlass :value="demo" :target="10" :size="80" /></div>
        <h2 class="fun-title text-center">Jump in</h2>
        <v-alert v-if="joinToken" type="success" variant="tonal" rounded="lg" class="mb-4" icon="mdi-party-popper" density="compact">
          You've got a group invite! Sign in to jump in.
        </v-alert>
        <p class="text-center text-medium-emphasis mb-5">
          Sign in with your Google account (Gmail). Splash Squad is invite-only: you need an email invite or a group link.
        </p>

        <div class="d-flex justify-center" style="min-height: 44px">
          <div ref="gbtn" class="gbtn"></div>
          <v-progress-circular v-if="cfg?.google_client_id === undefined && !error" indeterminate color="primary" />
        </div>
        <v-alert v-if="cfg && !cfg.google_client_id" type="info" variant="tonal" class="mt-1" rounded="lg" density="compact" icon="mdi-google">
          The "Continue with Google" button shows up here once Google sign-in is switched on.
        </v-alert>

        <v-alert v-if="error" type="warning" variant="tonal" class="mt-4" rounded="lg" icon="mdi-lock-outline">
          {{ error }}
        </v-alert>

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
</template>

<style scoped>
.hero { padding: 48px 0 110px; }
/* Google's button is a cross-origin iframe. When the page's color-scheme is dark and the
   iframe's is light, Chrome paints an opaque white backdrop behind it (white box around the
   blue pill). Matching the scheme keeps the iframe transparent. */
.gbtn { color-scheme: light; line-height: 0; }
.gbtn :deep(iframe) { color-scheme: light; }
.grid { display: grid; grid-template-columns: minmax(0, 1.1fr) minmax(0, .9fr); gap: 40px; align-items: center; max-width: 1180px; }
.auth { position: relative; margin-top: 70px; overflow: visible; }
.glass-wrap { position: absolute; top: -70px; left: 50%; transform: translateX(-50%); }
@media (max-width: 800px) {
  .grid { grid-template-columns: minmax(0, 1fr); }
}
</style>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, session } from './api'
import { mine } from './myWater'
import { APP_NAME } from './brand'
import { useTheme } from 'vuetify'
import { checkPush } from './push'
import { phoneBars } from './phone'
import WiggleDrop from './components/WiggleDrop.vue'
import ZoneCheck from './components/ZoneCheck.vue'
import { todayYmd } from './clock'

const route = useRoute()
const router = useRouter()
const tab = computed(() => (route.path.startsWith('/groups') || route.path.startsWith('/invite') || route.path.startsWith('/messages') ? '/groups' : route.path.startsWith('/goals') ? '/goals' : route.path.startsWith('/health') || route.path.startsWith('/body') || route.path.startsWith('/train') || route.path.startsWith('/plan') ? '/health' : route.path.startsWith('/me') || route.path.startsWith('/privacy') || route.path.startsWith('/delete-account') || route.path.startsWith('/badges') || route.path.startsWith('/admin') ? '/me' : '/'))
const showNav = computed(() => session.token && !route.path.startsWith('/login'))
const TABS = [
  { to: '/', zone: 'today', icon: 'mdi-cup-water', text: 'Today' },
  { to: '/health', zone: 'health', icon: 'mdi-heart-pulse', text: 'Health' },
  { to: '/goals', zone: 'goals', icon: 'mdi-flag-checkered', text: 'Goals' },
  { to: '/groups', zone: 'groups', icon: 'mdi-account-group', text: 'Groups' },
  { to: '/me', zone: 'me', icon: 'mdi-emoticon-happy-outline', text: 'Me' },
]
const root = document.documentElement
watch(tab, (t) => {
  root.dataset.zone = TABS.find((x) => x.to === t).zone
  document.querySelector('meta[name="theme-color"]')?.setAttribute('content', `rgb(${getComputedStyle(root).getPropertyValue('--zone')})`) // the browser's own bar
}, { immediate: true })
const inChat = computed(() => route.path.endsWith('/chat') || /^\/messages\/\d+/.test(route.path)) // chats use the bottom of the screen for typing

// how many messages I haven't read, in all chats I didn't mute
const unread = ref(0)
async function checkUnread() {
  if (!session.token || document.visibilityState !== 'visible') return
  try {
    unread.value = (await api('/dm/unread')).unread
    navigator.setAppBadge?.(unread.value)?.catch(() => {}) // the number on the app's icon
  } catch { /* ignore */ }
}
let unreadPoll
const opened = (e) => typeof e.data?.open === 'string' && e.data.open.startsWith('/') && router.push(e.data.open) // tapped a notification
onMounted(() => {
  checkUnread()
  unreadPoll = setInterval(checkUnread, 20000)
  document.addEventListener('visibilitychange', checkUnread)
  navigator.serviceWorker?.addEventListener('message', opened)
})
onBeforeUnmount(() => {
  clearInterval(unreadPoll)
  document.removeEventListener('visibilitychange', checkUnread)
  navigator.serviceWorker?.removeEventListener('message', opened)
})
watch(() => session.token, (t) => t && checkPush().catch(() => {}), { immediate: true })
watch(() => route.path, checkUnread)

const theme = useTheme()
watch(() => theme.global.current.value.dark, phoneBars, { immediate: true })

// Coming back to an app left open overnight, or changing time zone, starts the page again on the right day
const fresh = ref(0)
let shownDay = todayYmd()
function newDay() {
  if (document.visibilityState !== 'visible' || shownDay === todayYmd()) return
  shownDay = todayYmd()
  if (!inChat.value) fresh.value++
}
function zoneChanged() {
  shownDay = todayYmd()
  fresh.value++
}
// The phone app brought new steps or workouts from Health Connect (phone.js): show them
const synced = () => ['/', '/health', '/train'].includes(route.path) && fresh.value++
onMounted(() => {
  document.addEventListener('visibilitychange', newDay)
  window.addEventListener('health-synced', synced)
})
onBeforeUnmount(() => {
  document.removeEventListener('visibilitychange', newDay)
  window.removeEventListener('health-synced', synced)
})
</script>

<template>
  <v-app>
    <v-main>
      <!-- in the page itself, so it can never cover what comes after it -->
      <header v-if="showNav && !inChat" class="topbar">
        <RouterLink to="/" class="logo" :aria-label="`${APP_NAME} home`"><WiggleDrop :size="34" color="#fff" /><span>{{ APP_NAME }}</span></RouterLink>
        <v-btn to="/messages" icon variant="text" color="white" :aria-label="unread ? `Chats, ${unread} unread` : 'Chats'">
          <v-badge :model-value="unread > 0" :content="unread > 99 ? '99+' : unread" color="accent"><v-icon icon="mdi-message-text" size="26" /></v-badge>
        </v-btn>
      </header>
      <div v-else-if="!inChat" class="topgap" /> <!-- signed out: keeps the page clear of the phone's clock and camera -->
      <ZoneCheck v-if="showNav && !inChat" @switched="zoneChanged" />
      <RouterView :key="inChat ? route.path : `page-${fresh}`" />
      <div v-if="!inChat" style="height: 24px"></div>
    </v-main>

    <nav v-if="showNav && !inChat" class="tabs" aria-label="Main">
      <RouterLink v-for="t in TABS" :key="t.to" :to="t.to" class="tab" :class="{ on: tab === t.to }" :data-zone="t.zone" :aria-current="tab === t.to ? 'page' : undefined">
        <span class="blob"><v-icon :icon="t.icon" size="25" /></span><span>{{ t.text }}</span>
      </RouterLink>
    </nav>

    <v-snackbar :key="mine.message" :model-value="!!mine.message" :timeout="2600" color="accent" rounded="pill" location="top" @update:model-value="(v) => !v && (mine.message = '')">
      <b>{{ mine.message }}</b>
    </v-snackbar>
  </v-app>
</template>

<style scoped>
.topbar { position: sticky; top: 0; z-index: 1000; display: flex; align-items: center; gap: 8px; padding: calc(var(--bar-top) + 4px) 8px 4px 16px; background: rgb(var(--zone)); color: #fff; transition: background .35s; }
.topgap { position: sticky; top: 0; z-index: 1000; height: var(--bar-top); background: rgb(var(--zone)); }
.logo { flex: 1; min-width: 0; min-height: 48px; display: flex; align-items: center; gap: 10px; color: inherit; text-decoration: none; font: 600 21px/1.1 Fredoka, sans-serif; }
/* It takes the room its icons and words need, then adds the phone's own bar underneath */
.tabs { position: sticky; bottom: 0; z-index: 1000; display: flex; padding: 7px 4px calc(var(--bar-bottom) + 7px); background: rgb(var(--v-theme-surface)); box-shadow: 0 -2px 14px rgba(11, 60, 100, .12); }
.tab { flex: 1 1 0; min-width: 0; display: flex; flex-direction: column; align-items: center; gap: 2px; color: rgb(var(--v-theme-on-surface)); text-decoration: none; font: 700 12.5px/1.2 Nunito, sans-serif; -webkit-tap-highlight-color: transparent; }
.tab > span:last-child { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; opacity: .78; }
.blob { display: grid; place-items: center; width: 58px; max-width: 100%; height: 34px; border-radius: 99px; color: rgb(var(--zone)); transition: background .2s, transform .35s cubic-bezier(.3, 1.8, .5, 1); }
.v-theme--pondNight .tab:not(.on) .blob { color: inherit; opacity: .8; }
.tab.on .blob { background: rgb(var(--zone)); color: #fff; transform: translateY(-2px) scale(1.06); }
.tab.on > span:last-child { opacity: 1; font-weight: 800; }
.tab:focus-visible .blob, .logo:focus-visible { outline: 3px solid #ffb703; outline-offset: 2px; }
</style>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, session } from './api'
import { soundOn, toggleSound } from './fun'
import { mine } from './myWater'
import { APP_NAME } from './brand'
import { checkPush } from './push'
import WiggleDrop from './components/WiggleDrop.vue'
import ZoneCheck from './components/ZoneCheck.vue'
import { todayYmd } from './clock'

const route = useRoute()
const router = useRouter()
const tab = computed(() => (route.path.startsWith('/groups') || route.path.startsWith('/invite') || route.path.startsWith('/messages') ? '/groups' : route.path.startsWith('/goals') ? '/goals' : route.path.startsWith('/health') || route.path.startsWith('/body') || route.path.startsWith('/train') || route.path.startsWith('/plan') ? '/health' : route.path.startsWith('/me') || route.path.startsWith('/badges') || route.path.startsWith('/admin') ? '/me' : '/'))
const showNav = computed(() => session.token && !route.path.startsWith('/login'))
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
    <v-app-bar v-if="showNav && !inChat" color="primary" flat density="comfortable">
      <template #prepend>
        <v-btn to="/" variant="text" class="logo" :aria-label="`${APP_NAME} home`">
          <WiggleDrop :size="32" color="#fff" :wiggle="false" class="mr-2" />
          {{ APP_NAME }}
        </v-btn>
      </template>
      <v-spacer />
      <v-btn to="/messages" icon :aria-label="unread ? `Chats, ${unread} unread` : 'Chats'">
        <v-badge :model-value="unread > 0" :content="unread > 99 ? '99+' : unread" color="secondary"><v-icon icon="mdi-message-text" /></v-badge>
      </v-btn>
      <v-btn :icon="soundOn ? 'mdi-volume-high' : 'mdi-volume-off'" variant="text" :aria-label="soundOn ? 'Mute sounds' : 'Turn sounds on'" @click="toggleSound" />
      <v-btn to="/me" icon aria-label="Me and settings">
        <v-avatar size="34" :color="session.user?.color || 'secondary'">
          <v-img v-if="session.user?.picture" :src="session.user.picture" referrerpolicy="no-referrer" />
          <span v-else class="font-weight-bold text-white">{{ session.user?.name?.[0]?.toUpperCase() }}</span>
        </v-avatar>
      </v-btn>
    </v-app-bar>

    <v-main>
      <ZoneCheck v-if="showNav && !inChat" @switched="zoneChanged" />
      <RouterView :key="inChat ? route.path : `page-${fresh}`" />
      <div v-if="!inChat" style="height: 24px"></div>
    </v-main>

    <v-bottom-navigation v-if="showNav && !inChat" :model-value="tab" color="secondary" grow height="64" class="bnav">
      <v-btn value="/" to="/"><v-icon icon="mdi-cup-water" /><span>Today</span></v-btn>
      <v-btn value="/health" to="/health"><v-icon icon="mdi-heart-pulse" /><span>Health</span></v-btn>
      <v-btn value="/goals" to="/goals"><v-icon icon="mdi-flag-checkered" /><span>Goals</span></v-btn>
      <v-btn value="/groups" to="/groups"><v-icon icon="mdi-account-group" /><span>Groups</span></v-btn>
      <v-btn value="/me" to="/me"><v-icon icon="mdi-account-circle" /><span>Me</span></v-btn>
    </v-bottom-navigation>

    <v-snackbar :key="mine.message" :model-value="!!mine.message" :timeout="2600" color="accent" rounded="pill" location="top" @update:model-value="(v) => !v && (mine.message = '')">
      <b>{{ mine.message }}</b>
    </v-snackbar>
  </v-app>
</template>

<style scoped>
.logo { font: 700 21px Fredoka, sans-serif !important; letter-spacing: 0; }
.bnav { padding-bottom: env(safe-area-inset-bottom); }
</style>

import { createApp } from 'vue'
import { createRouter, createWebHistory } from 'vue-router'
import { createVuetify } from 'vuetify'
import 'vuetify/styles'
import '@mdi/font/css/materialdesignicons.css'
import App from './App.vue'
import { session } from './api'
import AuthView from './views/AuthView.vue'
import TodayView from './views/TodayView.vue'
import GroupsView from './views/GroupsView.vue'
import GroupView from './views/GroupView.vue'
import PrivacyView from './views/PrivacyView.vue'
import DeleteAccountView from './views/DeleteAccountView.vue'
import InviteView from './views/InviteView.vue'
import JoinView from './views/JoinView.vue'
import SettingsView from './views/SettingsView.vue'
import AdminView from './views/AdminView.vue'
import HealthView from './views/HealthView.vue'
import HealthSetupView from './views/HealthSetupView.vue'
import BodyView from './views/BodyView.vue'
import PlanView from './views/PlanView.vue'
import GoalsView from './views/GoalsView.vue'
import GoalView from './views/GoalView.vue'
import MessagesView from './views/MessagesView.vue'
import DmView from './views/DmView.vue'
import ChatView from './views/ChatView.vue'
import BadgesView from './views/BadgesView.vue'
import TrainView from './views/TrainView.vue'
import './style.css'
import { startWaves } from './waves'
import { startPhoneApp } from './phone'

// White text has to stay readable on these, so the light theme uses deep shades and the dark theme bright ones.
const light = { primary: '#0a78c8', secondary: '#cc4b00', accent: '#ffb703', success: '#0b8573', error: '#c93636' }
const dark = { primary: '#4bbcf5', secondary: '#ff8a5c', accent: '#ffc53d', success: '#2fcbb0', error: '#ff8a8a', 'on-primary': '#04263a', 'on-secondary': '#3a1400', 'on-success': '#04332b', 'on-error': '#3d0808' }

const vuetify = createVuetify({
  theme: {
    defaultTheme: matchMedia('(prefers-color-scheme: dark)').matches ? 'pondNight' : 'pond',
    themes: {
      pond: { dark: false, colors: { ...light, background: '#eef7fd', surface: '#ffffff', 'surface-variant': '#e6f6ff', 'on-surface-variant': '#0b2533', chart: '#0b7db8' } },
      pondNight: { dark: true, colors: { ...dark, background: '#071a24', surface: '#0f2a38', 'surface-variant': '#163a4c', 'on-surface-variant': '#e8f6ff', chart: '#3db5f0' } },
    },
  },
  defaults: {
    VBtn: { rounded: 'pill', class: 'text-none font-weight-bold' },
    VCard: { rounded: 'xl' },
    VTextField: { variant: 'outlined', rounded: 'lg', density: 'comfortable' },
    VSelect: { variant: 'outlined', rounded: 'lg', density: 'comfortable' },
    VAutocomplete: { variant: 'outlined', rounded: 'lg', density: 'comfortable' },
    VCombobox: { variant: 'outlined', rounded: 'lg', density: 'comfortable' },
    VTextarea: { variant: 'outlined', rounded: 'lg' },
  },
})

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/login', component: AuthView, meta: { open: true } },
    { path: '/privacy', component: PrivacyView, meta: { open: true } },
    { path: '/delete-account', component: DeleteAccountView, meta: { open: true } },
    { path: '/invite/:token', component: InviteView, props: true }, // signed out: the login page reads the link first
    { path: '/', component: TodayView },
    { path: '/groups', component: GroupsView },
    { path: '/groups/:id', component: GroupView, props: true },
    { path: '/groups/:id/chat', component: ChatView, props: true },
    { path: '/join/:token', component: JoinView, props: true },
    { path: '/health', component: HealthView },
    { path: '/health/setup', component: HealthSetupView },
    { path: '/body', component: BodyView },
    { path: '/plan', component: PlanView },
    { path: '/train', component: TrainView },
    { path: '/goals', component: GoalsView },
    { path: '/messages', component: MessagesView },
    { path: '/messages/:id', component: DmView, props: true },
    { path: '/goals/:id', component: GoalView, props: true },
    { path: '/me', component: SettingsView },
    { path: '/badges', component: BadgesView },
    { path: '/admin', component: AdminView, meta: { admin: true } },
    { path: '/:rest(.*)', redirect: '/' },
  ],
  scrollBehavior: () => ({ top: 0 }),
})

router.beforeEach((to) => {
  if (!to.meta.open && !session.token) return { path: '/login', query: { next: to.fullPath } }
  if (to.path === '/login' && session.token) return '/'
  if (to.meta.admin && session.user?.role !== 'admin') return '/'
})

createApp(App).use(router).use(vuetify).mount('#app')
startWaves()
startPhoneApp(router) // only does something inside the phone app

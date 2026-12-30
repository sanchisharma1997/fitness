<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import QRCode from 'qrcode'
import { api, session, addDays, mondayOf, parseYmd } from '../api'
import { mine, loadMine, entryFor, sip, isSaving } from '../myWater'
import WaterGlass from '../components/WaterGlass.vue'
import { APP_NAME } from '../brand'
import { todayYmd } from '../clock'
import MatchDay from '../components/MatchDay.vue'
import GroupExtras from '../components/GroupExtras.vue'
import PeoplePicker from '../components/PeoplePicker.vue'

const props = defineProps({ id: String })
const router = useRouter()
const part = ref('today')
const PARTS = [{ v: 'today', t: 'Today' }, { v: 'compete', t: 'Compete' }, { v: 'people', t: 'People' }]

const today = ref(todayYmd())
const weekStart = ref(mondayOf(today.value))
const day = ref(today.value)
const data = ref(null)
const error = ref('')
const snack = reactive({ show: false, text: '', color: 'primary' })
const party = ref(false)
const DAY_NAMES = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

async function load({ quiet = false } = {}) {
  try {
    data.value = await api(`/groups/${props.id}?start=${weekStart.value}`)
    error.value = ''
  } catch (e) {
    if (!quiet) error.value = e.message
  }
}
watch(weekStart, () => {
  data.value = null
  load()
  loadMine(weekStart.value)
})
let poll
onMounted(async () => {
  try {
    const me = await api('/me')
    today.value = me.today
    weekStart.value = mondayOf(me.today)
    day.value = me.today
  } catch { /* fall back to the date we know */ }
  load()
  loadMine(weekStart.value)
  // other people's sips show up within ~15 seconds
  poll = setInterval(() => document.visibilityState === 'visible' && !isSaving() && load({ quiet: true }), 15000)
})
onBeforeUnmount(() => clearInterval(poll))
watch(() => mine.saved, () => load({ quiet: true })) // my goals for the day may have moved
watch(() => mine.celebrate, () => {
  party.value = true
  setTimeout(() => (party.value = false), 1800)
})

// ---------- numbers ----------
const days = computed(() => Array.from({ length: 7 }, (_, i) => addDays(weekStart.value, i)))
const isThisWeek = computed(() => weekStart.value === mondayOf(today.value))
const server = computed(() => {
  const map = {}
  for (const i of data.value?.intake || []) map[i.user_id + '|' + i.day] = i
  return map
})
// My own numbers come from my live store, so my taps show instantly
const entry = (m, d) => (m.is_me ? entryFor(d) : server.value[m.user_id + '|' + d] || { glasses: 0, teas: 0 })
// how many of their own goals each person met (a count only: which ones stays private)
const scores = computed(() => Object.fromEntries((data.value?.scores || []).map((s) => [s.user_id + '|' + s.day, s])))
const scoreOf = (m, d) => scores.value[m.user_id + '|' + d]
const daysSoFar = computed(() => days.value.filter((d) => d <= today.value))
const group = computed(() => data.value?.group)
const runner = computed(() => ['owner', 'captain'].includes(group.value?.my_role))
// the crown: each day counts the same, as a share of that person's own goals
function goalShare(m) {
  const got = daysSoFar.value.map((d) => scoreOf(m, d)).reduce((sum, s) => sum + (s?.total ? s.met / s.total : 0), 0)
  return daysSoFar.value.length ? (got / daysSoFar.value.length) * 100 : 0
}
const members = computed(() =>
  (data.value?.members || [])
    .map((m) => {
      const perDay = days.value.map((d) => entry(m, d).glasses)
      const week = perDay.reduce((a, b) => a + b, 0)
      return { ...m, perDay, week, stars: perDay.filter((g) => g >= m.daily_target).length, share: goalShare(m) }
    })
    .sort((a, b) => b.is_me - a.is_me)
)
const ranked = computed(() => [...members.value].sort((a, b) => b.share - a.share || b.week - a.week))
const leader = computed(() => (ranked.value[0]?.share ? ranked.value[0] : null))
const totals = computed(() => {
  const glasses = members.value.reduce((a, m) => a + m.week, 0)
  const goal = members.value.reduce((a, m) => a + m.daily_target * 7, 0)
  return { liters: (glasses * 0.25).toFixed(1), pct: goal ? Math.round((glasses / goal) * 100) : 0 }
})
const weekLabel = computed(() => {
  const f = (s) => parseYmd(s).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })
  return `${f(days.value[0])} – ${f(days.value[6])}`
})
const dayLabel = computed(() =>
  day.value === today.value ? 'Today' : parseYmd(day.value).toLocaleDateString(undefined, { weekday: 'long' })
)
function shiftWeek(n) {
  weekStart.value = addDays(weekStart.value, 7 * n)
  day.value = weekStart.value === mondayOf(today.value) ? today.value : addDays(weekStart.value, 6)
}
const ROLE = { owner: 'Owner', captain: 'Captain', member: 'Member' }
const ROLE_COLOR = { owner: 'accent', captain: 'secondary', member: undefined }

// ---------- sharing ----------
const qrOpen = ref(false)
const qr = ref('')
async function showQr() {
  qr.value = await QRCode.toDataURL(group.value.share_link, { width: 280, margin: 1, color: { dark: '#0b2533', light: '#ffffff' } })
  qrOpen.value = true
}
const shareText = computed(() => `Join "${group.value?.name}" on ${APP_NAME}!`)
async function share() {
  const link = group.value.share_link
  if (navigator.share) {
    try {
      await navigator.share({ title: APP_NAME, text: shareText.value, url: link })
      return
    } catch (e) {
      if (e.name === 'AbortError') return
    }
  }
  copy(`${shareText.value} ${link}`)
}
async function copy(text) {
  try {
    await navigator.clipboard.writeText(text)
    toast('Link copied! Paste it in WhatsApp or anywhere.')
  } catch {
    toast("Couldn't copy. Long-press the link to copy it.", 'warning')
  }
}
async function freshLink() {
  ask('Make a new link?', 'The old link and QR code will stop working. People already in the group stay in.', 'New link', async () => {
    const r = await api(`/groups/${props.id}/new-link`, { method: 'POST' })
    data.value.group.share_link = r.share_link
    toast('Fresh link ready')
  })
}

// ---------- adding my own people ----------
const addable = ref([])
const picked = ref([])
const adding = ref(false)
async function loadAddable() {
  if (runner.value) addable.value = await api(`/groups/${props.id}/addable`).catch(() => [])
}
async function addPicked() {
  adding.value = true
  try {
    const { added } = await api(`/groups/${props.id}/members`, { method: 'POST', body: { user_ids: picked.value } })
    const names = addable.value.filter((p) => added.includes(p.id)).map((p) => p.name)
    toast(names.length === 1 ? `${names[0]} is in!` : `${names.length} people are in!`, 'success')
    load()
  } catch (e) {
    toast(e.message, 'error')
  } finally {
    adding.value = false
    picked.value = []
    loadAddable()
  }
}

// ---------- email invites ----------
const inviteEmail = ref('')
const invites = ref([])
async function loadInvites() {
  if (runner.value) invites.value = await api(`/groups/${props.id}/invites`).catch(() => [])
}
watch(runner, () => {
  loadInvites()
  loadAddable()
})
async function sendInvite() {
  try {
    const r = await api(`/groups/${props.id}/invites`, { method: 'POST', body: { email: inviteEmail.value.trim() } })
    toast(r.emailed ? `Invite sent to ${inviteEmail.value.trim()}` : `Invite saved. The email couldn't be sent, so share the link with them instead.`, r.emailed ? 'success' : 'warning')
    inviteEmail.value = ''
    loadInvites()
  } catch (e) {
    toast(e.message, 'error')
  }
}
async function cancelInvite(i) {
  await api(`/groups/${props.id}/invites/${i.id}`, { method: 'DELETE' }).catch((e) => toast(e.message, 'error'))
  loadInvites()
}

// ---------- people ----------
async function setRole(m, role) {
  try {
    await api(`/groups/${props.id}/members/${m.user_id}`, { method: 'PATCH', body: { role } })
    toast(`${m.name} is now ${role === 'captain' ? 'a captain' : 'a member'}`)
    load()
  } catch (e) {
    toast(e.message, 'error')
  }
}
const canRemove = (m) => !m.is_me && m.role !== 'owner' && (group.value.my_role === 'owner' || (group.value.my_role === 'captain' && m.role === 'member'))
const removeMember = (m) =>
  ask(`Remove ${m.name}?`, 'They leave this group. Their glasses stay with them and in their other groups.', 'Remove', async () => {
    await api(`/groups/${props.id}/members/${m.user_id}`, { method: 'DELETE' })
    load()
    loadAddable()
  })
const leave = () =>
  ask('Leave this group?', group.value.my_role === 'owner' ? 'A captain (or another member) will take over as owner.' : 'Your glasses stay with you and in your other groups.', 'Leave', async () => {
    await api(`/groups/${props.id}/leave`, { method: 'DELETE' })
    router.replace('/groups')
  })
const deleteGroup = () =>
  ask(`Delete ${group.value.name}?`, "The group's scoreboard goes away for everyone. People keep their own glasses. This can't be undone.", 'Delete', async () => {
    await api(`/groups/${props.id}`, { method: 'DELETE' })
    router.replace('/groups')
  })
const renaming = ref(null)
async function saveName() {
  try {
    await api(`/groups/${props.id}`, { method: 'PATCH', body: { name: renaming.value } })
    data.value.group.name = renaming.value
    renaming.value = null
  } catch (e) {
    toast(e.message, 'error')
  }
}

// ---------- little helpers ----------
const confirm = reactive({ show: false, title: '', text: '', ok: '', run: null })
function ask(title, text, ok, run) {
  Object.assign(confirm, { show: true, title, text, ok, run })
}
async function runConfirm() {
  confirm.show = false
  try {
    await confirm.run()
  } catch (e) {
    toast(e.message, 'error')
  }
}
async function messageMember(m) {
  const { id } = await api('/dm', { method: 'POST', body: { user_id: m.user_id } })
  router.push('/messages/' + id)
}
function toast(text, color = 'primary') {
  Object.assign(snack, { show: true, text, color })
}
</script>

<template>
  <section class="band">
    <v-container class="wide">
      <v-alert v-if="error" type="error" variant="tonal" rounded="lg">{{ error }}</v-alert>
      <template v-if="group">
        <div class="d-flex align-center ga-1">
          <v-btn icon="mdi-arrow-left" variant="text" to="/groups" aria-label="Back to groups" class="ml-n3 flex-shrink-0" />
          <h1 class="fun-title flex-grow-1 mb-0 gname">{{ group.name }}</h1>
          <v-btn :to="`/groups/${group.id}/chat`" color="accent" variant="flat" prepend-icon="mdi-chat-processing" class="flex-shrink-0">Chat</v-btn>
        </div>
        <div class="seg" role="group" aria-label="Parts of this page">
          <button v-for="p in PARTS" :key="p.v" type="button" :class="{ on: part === p.v }" :aria-pressed="part === p.v" @click="part = p.v">{{ p.t }}</button>
        </div>
      </template>
      <h1 v-else-if="!error" class="fun-title">Filling the pool…</h1>
    </v-container>
  </section>

  <v-container v-if="group" class="lift wide main">
    <div v-show="part !== 'people'" class="weekbar chunky">
      <v-btn icon="mdi-chevron-left" variant="text" size="small" aria-label="Previous week" @click="shiftWeek(-1)" />
      <b>{{ weekLabel }}</b>
      <v-btn icon="mdi-chevron-right" variant="text" size="small" aria-label="Next week" :disabled="isThisWeek" @click="shiftWeek(1)" />
    </div>
    <!-- day picker -->
    <div v-show="part === 'today'" class="days">
      <button v-for="(d, i) in days" :key="d" class="dayb" :class="{ on: d === day, today: d === today }" :disabled="d > today" @click="day = d">
        <span>{{ DAY_NAMES[i] }}</span><small>{{ parseYmd(d).getDate() }}</small>
      </button>
    </div>

    <div v-show="part === 'today'" class="stats">
      <div class="stat sun"><span>👑 Leading</span><b>{{ leader ? (leader.is_me ? 'You!' : leader.name) : 'Up for grabs' }}</b></div>
      <div class="stat sky"><span>💧 Together</span><b>{{ totals.liters }} L</b></div>
      <div class="stat mint"><span>🎯 Group goal</span><b>{{ totals.pct }}%</b></div>
    </div>

    <h2 v-show="part === 'today'" class="fun-title mb-n2">{{ dayLabel }} in the group</h2>

    <div v-show="part === 'today'" class="pool">
      <v-card v-for="m in members" :key="m.user_id" class="person chunky" :class="{ me: m.is_me, party: party && m.is_me }" :style="{ '--c': m.color }" elevation="0">
        <div v-if="party && m.is_me" class="splash" aria-hidden="true"><i v-for="n in 12" :key="n" :style="{ '--a': n * 30 + 'deg' }"></i></div>
        <div class="phead">
          <v-avatar :color="m.color" size="34">
            <v-img v-if="m.picture" :src="m.picture" referrerpolicy="no-referrer" />
            <span v-else class="fun-title text-white">{{ m.name[0].toUpperCase() }}</span>
          </v-avatar>
          <b class="pname">{{ m.is_me ? 'You' : m.name }}</b>
        </div>
        <div class="badges">
          <v-chip v-if="leader && leader.user_id === m.user_id" size="x-small" color="accent" variant="flat" prepend-icon="mdi-crown">Leader</v-chip>
          <v-chip v-if="scoreOf(m, day)" size="x-small" variant="tonal" :color="scoreOf(m, day).met === scoreOf(m, day).total ? 'success' : undefined">{{ scoreOf(m, day).met }} of {{ scoreOf(m, day).total }} goals</v-chip>
          <v-chip v-if="m.role !== 'member'" size="x-small" variant="tonal">{{ ROLE[m.role] }}</v-chip>
        </div>
        <div v-if="m.badges?.length" class="worn"><span v-for="b in m.badges" :key="b.key" role="img" :title="`${b.name}: ${b.how}`" :aria-label="`Badge: ${b.name}`">{{ b.emoji }}</span></div>
        <WaterGlass :value="entry(m, day).glasses" :target="m.daily_target" :color="m.color" :size="86" :tappable="m.is_me" class="mx-auto" @tap="sip(day, 1)" />
        <p class="count"><b>{{ entry(m, day).glasses }}</b>/{{ m.daily_target }}</p>
        <v-progress-linear :model-value="(entry(m, day).glasses / m.daily_target) * 100" :color="entry(m, day).glasses >= m.daily_target ? 'accent' : m.color" height="8" rounded />
        <div v-if="m.is_me" class="d-flex ga-1 mt-2">
          <v-btn class="flex-grow-1" size="small" :color="m.color" variant="flat" @click="sip(day, 1)">+ Glass</v-btn>
          <v-btn size="small" variant="tonal" icon="mdi-undo" :disabled="!entry(m, day).glasses" aria-label="Oops, take one away" @click="sip(day, -1)" />
        </div>
      </v-card>
    </div>

    <v-row v-show="part === 'compete'">
      <v-col cols="12" md="6">
        <v-card class="chunky pa-5" elevation="0" height="100%">
          <h2 class="fun-title">Race to the crown</h2>
          <p class="text-medium-emphasis mb-4">Whoever meets the biggest share of their own goals by Sunday night wins the week.</p>
          <TransitionGroup tag="ol" name="race" class="board">
            <li v-for="(m, i) in ranked" :key="m.user_id">
              <v-avatar :color="i === 0 && m.share ? 'accent' : 'surface-variant'" size="36" class="fun-title">
                <v-icon v-if="i === 0 && m.share" icon="mdi-crown" /><span v-else>{{ i + 1 }}</span>
              </v-avatar>
              <div class="flex-1-1">
                <div class="d-flex justify-space-between flex-wrap">
                  <b>{{ m.is_me ? 'You' : m.name }}</b>
                  <span><b>{{ Math.round(m.share) }}%</b> <span class="text-medium-emphasis">of goals</span></span>
                </div>
                <v-progress-linear :model-value="m.share" :color="m.color" height="12" rounded class="my-1" />
              </div>
            </li>
          </TransitionGroup>
        </v-card>
      </v-col>
      <v-col cols="12" md="6">
        <v-card class="chunky pa-5" elevation="0" height="100%">
          <h2 class="fun-title">The week at a glance</h2>
          <p class="text-medium-emphasis mb-4">Glasses of water. Gold = water goal hit. Tap a day to jump to it.</p>
          <div class="scroll">
            <table class="grid">
              <thead><tr><th></th><th v-for="(d, i) in days" :key="d" :class="{ sel: d === day }">{{ DAY_NAMES[i].slice(0, 2) }}</th><th><v-icon icon="mdi-star" size="15" color="accent" /></th></tr></thead>
              <tbody>
                <tr v-for="m in members" :key="m.user_id">
                  <th>{{ m.is_me ? 'You' : m.name }}</th>
                  <td v-for="(g, i) in m.perDay" :key="i" :class="{ hit: g >= m.daily_target, sel: days[i] === day, zero: !g }">
                    <button class="cell" :disabled="days[i] > today" @click="day = days[i]">{{ days[i] > today ? '' : g }}</button>
                  </td>
                  <td class="stars">{{ m.stars }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </v-card>
      </v-col>
    </v-row>

    <MatchDay v-show="part === 'compete'" :group-id="group.id" />
    <GroupExtras :group-id="group.id" :role="group.my_role" :part="part" />

    <!-- invite people (owner + captains) -->
    <v-card v-if="runner" v-show="part === 'people'" class="chunky pa-5" elevation="0">
      <h2 class="fun-title mb-1">Bring people in</h2>
      <template v-if="addable.length">
        <p class="text-medium-emphasis mb-3">Pick from your people. They're in straight away.</p>
        <PeoplePicker v-model="picked" :people="addable" />
        <v-btn color="secondary" class="mt-3" prepend-icon="mdi-account-plus" :disabled="!picked.length" :loading="adding" @click="addPicked">{{ picked.length ? `Add ${picked.length}` : 'Add' }}</v-btn>
        <v-divider class="my-5" />
      </template>
      <p class="text-medium-emphasis mb-4">{{ addable.length ? 'Someone new? Share' : 'Share' }} the link or QR code, or send an email invite.</p>
      <div class="share">
        <v-sheet rounded="lg" class="linkbox pa-3 text-body-2">{{ group.share_link }}</v-sheet>
        <div class="d-flex flex-wrap ga-2">
          <v-btn color="primary" variant="flat" prepend-icon="mdi-share-variant" @click="share">Share link</v-btn>
          <v-btn color="primary" variant="tonal" prepend-icon="mdi-qrcode" @click="showQr">QR code</v-btn>
          <v-btn variant="text" size="small" prepend-icon="mdi-refresh" @click="freshLink">New link</v-btn>
        </div>
      </div>
      <v-divider class="my-5" />
      <form class="d-flex ga-2 align-start" @submit.prevent="sendInvite">
        <v-text-field id="invite-email" v-model="inviteEmail" label="Their email (Gmail)" type="email" prepend-inner-icon="mdi-email-outline" required hide-details class="flex-grow-1" />
        <v-btn type="submit" color="secondary" size="large" height="48" prepend-icon="mdi-send">Invite</v-btn>
      </form>
      <div v-if="invites.length" class="mt-4">
        <p class="text-body-2 font-weight-bold mb-1">Waiting to join</p>
        <v-chip v-for="i in invites" :key="i.id" class="mr-2 mb-2" closable prepend-icon="mdi-email-fast-outline" @click:close="cancelInvite(i)">{{ i.email }}</v-chip>
      </div>
    </v-card>

    <!-- people -->
    <v-card v-show="part === 'people'" class="chunky pa-5" elevation="0">
      <h2 class="fun-title">Who's in</h2>
      <v-list lines="two" class="bg-transparent">
        <v-list-item v-for="m in members" :key="m.user_id" class="px-0" :title="m.is_me ? m.name + ' (you)' : m.name" :subtitle="`${ROLE[m.role]} · goal ${m.daily_target}/day`">
          <template #prepend>
            <v-avatar :color="m.color" size="40">
              <v-img v-if="m.picture" :src="m.picture" referrerpolicy="no-referrer" />
              <span v-else class="fun-title text-white">{{ m.name[0].toUpperCase() }}</span>
            </v-avatar>
          </template>
          <template #append>
            <v-menu v-if="group.my_role === 'owner' && !m.is_me && m.role !== 'owner'">
              <template #activator="{ props }"><v-btn v-bind="props" icon="mdi-shield-account" variant="text" size="small" :aria-label="`Change ${m.name}'s role`" /></template>
              <v-list density="compact">
                <v-list-item :active="m.role === 'captain'" prepend-icon="mdi-shield-star" title="Make captain" subtitle="Can invite and remove members" @click="setRole(m, 'captain')" />
                <v-list-item :active="m.role === 'member'" prepend-icon="mdi-account" title="Make member" @click="setRole(m, 'member')" />
              </v-list>
            </v-menu>
            <v-btn v-if="!m.is_me" icon="mdi-message-text-outline" variant="text" size="small" color="primary" :aria-label="`Message ${m.name}`" @click="messageMember(m)" />
            <v-btn v-if="canRemove(m)" icon="mdi-account-remove" variant="text" size="small" color="error" :aria-label="`Remove ${m.name}`" @click="removeMember(m)" />
          </template>
        </v-list-item>
      </v-list>
      <div class="d-flex flex-wrap ga-2 mt-2">
        <v-btn v-if="runner" variant="tonal" size="small" prepend-icon="mdi-pencil" @click="renaming = group.name">Rename</v-btn>
        <v-btn variant="outlined" size="small" prepend-icon="mdi-exit-run" @click="leave">Leave group</v-btn>
        <v-btn v-if="group.my_role === 'owner'" variant="text" size="small" color="error" prepend-icon="mdi-delete" @click="deleteGroup">Delete group</v-btn>
      </div>
    </v-card>
  </v-container>

  <!-- dialogs -->
  <v-dialog v-model="qrOpen" max-width="360">
    <v-card class="pa-4 text-center">
      <v-card-title class="fun-title">Scan to join</v-card-title>
      <p class="text-medium-emphasis text-body-2">Point a phone camera at this code.</p>
      <img :src="qr" alt="QR code for the group's join link" width="260" height="260" class="mx-auto my-2 qr" />
      <div class="fun-title text-h6">{{ group?.name }}</div>
      <v-card-actions><v-spacer /><v-btn color="primary" variant="flat" @click="qrOpen = false">Done</v-btn></v-card-actions>
    </v-card>
  </v-dialog>

  <v-dialog :model-value="renaming !== null" max-width="420" @update:model-value="renaming = null">
    <v-card class="pa-2">
      <v-card-title class="fun-title">Rename group</v-card-title>
      <v-card-text>
        <form id="rename" @submit.prevent="saveName"><v-text-field id="rename-group" v-model="renaming" label="Group name" maxlength="80" autofocus /></form>
      </v-card-text>
      <v-card-actions><v-spacer /><v-btn variant="text" @click="renaming = null">Cancel</v-btn><v-btn type="submit" form="rename" color="primary" variant="flat">Save</v-btn></v-card-actions>
    </v-card>
  </v-dialog>

  <v-dialog v-model="confirm.show" max-width="420">
    <v-card class="pa-2">
      <v-card-title class="fun-title">{{ confirm.title }}</v-card-title>
      <v-card-text>{{ confirm.text }}</v-card-text>
      <v-card-actions><v-spacer /><v-btn variant="text" @click="confirm.show = false">Keep it</v-btn><v-btn color="error" variant="flat" @click="runConfirm">{{ confirm.ok }}</v-btn></v-card-actions>
    </v-card>
  </v-dialog>

  <v-snackbar v-model="snack.show" :color="snack.color" timeout="3000" rounded="pill" location="top"><b>{{ snack.text }}</b></v-snackbar>
</template>

<style scoped>
.wide { max-width: 1100px; }
.main { display: grid; gap: 20px; grid-template-columns: minmax(0, 1fr); }
.main > * { min-width: 0; }
.gname { min-width: 0; overflow-wrap: anywhere; }
.weekbar { display: flex; align-items: center; justify-content: space-between; padding: 3px 6px; border-radius: 99px; background: rgb(var(--v-theme-surface)); }
.stats { display: flex; gap: 8px; flex-wrap: wrap; }
.stat { border-radius: 20px; padding: 10px 12px; display: grid; min-width: 96px; flex: 1 1 0; }
.stat span { font-size: 13px; font-weight: 700; }
.stat b { font: 600 20px/1.2 Fredoka, sans-serif; overflow-wrap: anywhere; }

.days { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 4px; }
.dayb {
  display: grid; place-items: center; padding: 8px 0; border-radius: 14px; min-height: 54px; cursor: pointer;
  background: rgb(var(--v-theme-surface)); color: inherit; font: 700 13px Nunito, sans-serif; border: 0;
}
.dayb small { opacity: .7; }
.dayb.today:not(.on) { color: rgb(var(--zone)); }
.v-theme--pondNight .dayb.today:not(.on) { color: inherit; }
.dayb.on { background: rgb(var(--zone)); color: #fff; }
.dayb:disabled { opacity: .4; cursor: default; }

.pool { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 12px; }
.person { padding: 12px; text-align: center; position: relative; overflow: hidden; }
.person.me { outline: 3px solid var(--c); outline-offset: -3px; }
.phead { display: flex; align-items: center; gap: 8px; text-align: start; }
.pname { overflow-wrap: anywhere; }
.badges { display: flex; flex-wrap: wrap; gap: 4px; min-height: 22px; margin: 6px 0 4px; }
.worn { display: flex; justify-content: center; gap: 6px; margin: 4px 0 6px; font-size: 17px; }
.worn span { width: 32px; height: 32px; display: grid; place-items: center; border-radius: 50%; background: #ffd166; }
.count { margin: 4px 0; font-size: 15px; }
.count b { font: 700 26px Fredoka, sans-serif; }
.party { animation: wiggle .5s; }
.splash { position: absolute; left: 50%; top: 45%; pointer-events: none; z-index: 2; }
.splash i { position: absolute; width: 12px; height: 16px; background: var(--c); border-radius: 50% 50% 50% 50% / 60% 60% 40% 40%; transform: rotate(var(--a)); animation: burst 1s ease-out forwards; }
.splash i:nth-child(3n) { background: #ffb703; }
@keyframes burst { to { transform: rotate(var(--a)) translateY(-110px) scale(.4); opacity: 0; } }
@keyframes wiggle { 30% { transform: rotate(-2deg) scale(1.03) } 60% { transform: rotate(2deg) } }

.board { list-style: none; padding: 0; margin: 0; display: grid; gap: 12px; }
.board li { display: flex; gap: 12px; align-items: center; }
.race-move { transition: transform .5s; }
.scroll { overflow-x: auto; }
.grid { border-collapse: separate; border-spacing: 3px; width: 100%; }
.grid th { font-size: 13px; text-align: start; font-weight: 800; }
.grid thead th { text-align: center; opacity: .7; }
.grid thead th.sel { color: rgb(var(--v-theme-secondary)); opacity: 1; }
.grid tbody th { white-space: nowrap; padding-inline-end: 6px; max-width: 90px; overflow: hidden; text-overflow: ellipsis; }
.grid td { padding: 0; }
.cell { width: 100%; min-width: 30px; min-height: 36px; border-radius: 10px; background: rgb(var(--v-theme-surface-variant)); color: inherit; font: 700 14px Nunito, sans-serif; border: 0; cursor: pointer; }
.cell:disabled { cursor: default; opacity: .4; }
.hit .cell { background: #ffb703; color: #3a2a00; }
.zero .cell { opacity: .55; }
.sel .cell { outline: 2px solid rgb(var(--v-theme-secondary)); }
.stars { text-align: center; font-weight: 800; }

.share { display: grid; gap: 10px; }
.linkbox { background: rgb(var(--v-theme-surface-variant)); overflow-wrap: anywhere; user-select: all; font-family: ui-monospace, monospace; }
.qr { display: block; border-radius: 12px; }
@media (max-width: 420px) {
  .pool { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
}
</style>

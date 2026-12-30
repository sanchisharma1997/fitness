<script setup>
// On a group page: the challenge board (or a way to start one) and the coach switch.
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import { chime } from '../fun'
import ChallengePicker from './ChallengePicker.vue'

const props = defineProps({ groupId: [String, Number], role: String, part: String })
const router = useRouter()
const data = ref(null)
const streak = ref(null)
const people = ref([])
const error = ref('')
const starting = ref(false)
const choice = ref(null)
const busy = ref(false)
const confirmEnd = ref(false)
let poll

async function load() {
  try {
    const [c, st] = await Promise.all([api(`/groups/${props.groupId}/challenge`), api(`/groups/${props.groupId}/streak`)])
    data.value = c
    streak.value = st
    people.value = c.board.length ? c.board : (await api(`/groups/${props.groupId}`)).members.map((m) => ({ id: m.user_id, name: m.name, color: m.color, picture: m.picture, is_me: m.is_me }))
  } catch (e) {
    error.value = e.message
  }
}
onMounted(() => {
  load()
  poll = setInterval(() => document.visibilityState === 'visible' && load(), 20000)
})
onBeforeUnmount(() => clearInterval(poll))

async function start() {
  busy.value = true
  error.value = ''
  try {
    const body = { ...choice.value, tasks: (choice.value.tasks || []).filter((t) => t.label.trim()) }
    await api(`/groups/${props.groupId}/challenge`, { method: 'POST', body })
    await api(`/groups/${props.groupId}/challenge/join`, { method: 'POST' })
    chime()
    starting.value = false
    await load()
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
async function join() {
  const { goal_id } = await api(`/groups/${props.groupId}/challenge/join`, { method: 'POST' })
  chime()
  router.push('/goals/' + goal_id)
}
async function endIt() {
  confirmEnd.value = false
  await api(`/groups/${props.groupId}/challenge`, { method: 'DELETE' })
  await load()
}
async function setCoach(v) {
  data.value.coach_on = (await api(`/groups/${props.groupId}/settings`, { method: 'PATCH', body: { coach_on: v } })).coach_on
}
const medal = (i) => ['🥇', '🥈', '🥉'][i] || `${i + 1}`
const canStart = () => choice.value?.program && (choice.value.program !== 'custom' || choice.value.tasks?.some((t) => t.label.trim()))
</script>

<template>
  <div v-if="data" v-show="part !== 'today' || streak" class="d-grid">
    <v-alert v-if="error" type="error" variant="tonal" rounded="lg" closable @click:close="error = ''">{{ error }}</v-alert>

    <!-- streaks -->
    <v-card v-if="streak" v-show="part === 'today'" class="chunky pa-5" elevation="0" :class="{ litcard: streak.today.met }">
      <div class="d-flex align-center ga-3">
        <div class="fire" :class="{ lit: streak.today.met }">🔥</div>
        <div class="flex-grow-1">
          <h2 class="fun-title">Group streak: {{ streak.group_streak }} day{{ streak.group_streak === 1 ? '' : 's' }}</h2>
          <div class="text-body-2">{{ streak.today.met ? "Today's is in! 🎉" : 'To keep it today, the group needs both:' }}</div>
        </div>
        <div v-if="streak.shields" class="shields" :title="`${streak.shields} shield${streak.shields === 1 ? '' : 's'}: each saves the streak if the group misses a day`" :aria-label="`${streak.shields} shields`">{{ '🛡️'.repeat(streak.shields) }}</div>
      </div>
      <p v-if="streak.saved_yesterday" class="text-body-2 mt-3 mb-0">🛡️ A shield saved the streak yesterday.</p>
      <template v-if="!streak.today.met">
        <div class="mt-3">
          <div class="d-flex justify-space-between text-body-2 mb-1">
            <span>{{ streak.today.kind === 'challenge' ? '✅ Checklists ticked together' : '💧 Water together' }}</span>
            <b>{{ streak.today.pct }}% / {{ streak.today.need_pct }}%</b>
          </div>
          <div class="bar"><div class="fill" :style="{ width: Math.min(100, (streak.today.pct / streak.today.need_pct) * 100) + '%' }" :class="{ ok: streak.today.pct >= streak.today.need_pct }" /></div>
        </div>
        <div class="mt-3 text-body-2">📸 Meal photos in the chat: <b>{{ streak.today.photos }} of {{ streak.today.need_photos }}</b><template v-if="streak.today.people > 1"> (half the group is enough)</template></div>
        <div class="d-flex flex-wrap ga-2 mt-2">
          <div v-for="p in people" :key="p.id" class="who" :class="{ done: !streak.today.missing.some((m) => m.id === p.id) }">
            <v-avatar :color="p.color" size="34"><v-img v-if="p.picture" :src="p.picture" referrerpolicy="no-referrer" /><span v-else class="text-white font-weight-bold">{{ p.name[0].toUpperCase() }}</span></v-avatar>
            <span v-if="!streak.today.missing.some((m) => m.id === p.id)" class="tick">✅</span>
          </div>
        </div>
        <v-btn :to="`/groups/${groupId}/chat`" size="small" variant="tonal" color="secondary" prepend-icon="mdi-camera" class="mt-3">Share my plate</v-btn>
      </template>
      <div class="mt-4">
        <div class="text-caption font-weight-bold mb-1">Everyone's own goals today, and their streak</div>
        <div class="d-flex flex-wrap ga-2">
          <v-chip v-for="p in people" :key="p.id" size="small" :variant="streak.scores[p.id]?.good ? 'flat' : 'outlined'" :color="streak.scores[p.id]?.good ? 'secondary' : undefined">
            {{ p.is_me ? 'You' : p.name.split(' ')[0] }}<template v-if="streak.scores[p.id]">&nbsp;<b>{{ streak.scores[p.id].met }}/{{ streak.scores[p.id].total }}</b></template>&nbsp;· 🔥 {{ streak.members[p.id] || 0 }}
          </v-chip>
        </div>
        <p class="text-caption text-medium-emphasis mt-2 mb-0">Only the count is shared, never which goals. Every 7 group streak days earn a shield (up to 2), and a shield covers one missed day.</p>
      </div>
    </v-card>

    <!-- the challenge board -->
    <v-card v-if="data.challenge" v-show="part === 'compete'" class="chunky pa-5 board" elevation="0">
      <div class="d-flex align-center ga-2 mb-1">
        <span class="big">{{ data.challenge.emoji }}</span>
        <div class="flex-grow-1">
          <h2 class="fun-title">{{ data.challenge.title }}</h2>
          <div class="text-caption">Group challenge · started {{ new Date(data.challenge.started_on + 'T12:00').toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) }}</div>
        </div>
      </div>

      <div v-if="!data.my_goal_id" class="join pa-3 my-3">
        <b>Join in!</b> Your daily checklist goes into your Goals tab. The group sees only your day, ticks and streak, never your notes.
        <v-btn color="secondary" block class="mt-2" prepend-icon="mdi-flag-checkered" @click="join">I'm in</v-btn>
      </div>
      <v-btn v-else color="secondary" variant="tonal" block class="my-3" prepend-icon="mdi-checkbox-marked-outline" :to="'/goals/' + data.my_goal_id">Tick today's list</v-btn>

      <div v-for="(r, i) in data.board.filter((x) => x.joined)" :key="r.id" class="row" :class="{ me: r.is_me }">
        <div class="rank">{{ medal(i) }}</div>
        <v-avatar :color="r.color" size="36">
          <v-img v-if="r.picture" :src="r.picture" referrerpolicy="no-referrer" />
          <span v-else class="text-white font-weight-bold">{{ r.name[0].toUpperCase() }}</span>
        </v-avatar>
        <div class="flex-grow-1" style="min-width: 0">
          <div class="font-weight-bold text-truncate">{{ r.is_me ? 'You' : r.name }}</div>
          <div class="text-caption">
            Day {{ r.day_number }}<span v-if="data.challenge.length"> of {{ data.challenge.length }}</span>
            · {{ r.full_days }} full day{{ r.full_days === 1 ? '' : 's' }}<span v-if="r.streak"> · 🔥 {{ r.streak }}</span>
          </div>
          <v-progress-linear :model-value="r.today_total ? (r.today_done / r.today_total) * 100 : 0" :color="r.today_done === r.today_total ? 'success' : 'secondary'" height="8" rounded class="mt-1" />
        </div>
        <div class="today" :class="{ done: r.today_done === r.today_total }">{{ r.today_done }}/{{ r.today_total }}</div>
      </div>
      <p v-if="data.board.some((x) => !x.joined)" class="text-caption text-medium-emphasis mt-3 mb-0">
        Not joined yet: {{ data.board.filter((x) => !x.joined).map((x) => (x.is_me ? 'you' : x.name.split(' ')[0])).join(', ') }}
      </p>
      <v-btn v-if="role === 'owner'" variant="text" size="small" color="error" class="mt-2" @click="confirmEnd = true">End the challenge</v-btn>
    </v-card>

    <v-card v-else-if="data.can_run" v-show="part === 'compete'" class="chunky pa-5" elevation="0">
      <h2 class="fun-title mb-1">🏆 Do a challenge together</h2>
      <p class="text-body-2 mb-3">Pick a goal like 75 Hard. Everyone ticks their own list, and a live board shows who's on which day.</p>
      <v-btn color="secondary" prepend-icon="mdi-flag-checkered" @click="starting = true">Start a group challenge</v-btn>
    </v-card>

    <!-- coach switch -->
    <v-card v-if="data.can_run" v-show="part === 'people'" class="chunky px-5 py-2" elevation="0">
      <v-switch :model-value="data.coach_on" color="accent" hide-details inset @update:model-value="setCoach">
        <template #label>
          <div>
            <div class="font-weight-bold">Coach Splash in the chat</div>
            <div class="text-caption">{{ data.coach_on ? 'Comments on photos, answers @coach and sends nudges' : 'Off: just people chatting. Photos are still safety-checked.' }}</div>
          </div>
        </template>
      </v-switch>
    </v-card>
  </div>

  <v-dialog v-model="starting" max-width="520" scrollable>
    <v-card class="pa-5">
      <div class="fun-title text-h5 mb-1">Group challenge</div>
      <p class="text-body-2 mb-3">Everyone in the group can join. Only numbers are shared on the board.</p>
      <ChallengePicker v-model="choice" />
      <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mt-3">{{ error }}</v-alert>
      <div class="d-flex mt-4">
        <v-btn variant="text" @click="starting = false">Cancel</v-btn>
        <v-spacer />
        <v-btn color="secondary" :loading="busy" :disabled="!canStart()" @click="start">Start it</v-btn>
      </div>
    </v-card>
  </v-dialog>

  <v-dialog v-model="confirmEnd" max-width="400">
    <v-card class="pa-5">
      <div class="fun-title text-h6 mb-2">End the challenge?</div>
      <p>The board goes away. Everyone keeps their own goal and ticks in their Goals tab.</p>
      <div class="d-flex"><v-btn variant="text" @click="confirmEnd = false">Keep going</v-btn><v-spacer /><v-btn color="error" @click="endIt">End it</v-btn></div>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.d-grid { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); }
.big { font-size: 38px; line-height: 1; }
.fire { font-size: 44px; line-height: 1; filter: grayscale(1); opacity: .55; }
.fire.lit { filter: none; opacity: 1; animation: flick 1.2s ease-in-out infinite; }
@keyframes flick { 50% { transform: scale(1.12) rotate(-4deg); } }
.shields { font-size: 24px; white-space: nowrap; }
.litcard { background: var(--sun); color: var(--sun-ink); }
.bar { height: 12px; border-radius: 99px; background: rgba(var(--v-theme-primary), .12); overflow: hidden; }
.fill { height: 100%; background: rgb(var(--v-theme-secondary)); border-radius: 99px; transition: width .5s; }
.fill.ok { background: rgb(var(--v-theme-success)); }
.who { position: relative; opacity: .5; }
.who.done { opacity: 1; }
.who .tick { position: absolute; right: -4px; bottom: -4px; font-size: 13px; }
.join { border: 2px dashed rgba(var(--v-theme-secondary), .5); border-radius: 14px; }
.row { display: flex; align-items: center; gap: 10px; padding: 8px 0; border-bottom: 1px dashed rgba(var(--v-theme-primary), .15); }
.row.me { background: rgba(var(--v-theme-secondary), .07); border-radius: 12px; padding: 8px; }
.rank { width: 26px; text-align: center; font-weight: 800; font-size: 18px; }
.today { font-weight: 800; font-size: 15px; min-width: 38px; text-align: right; color: rgb(var(--v-theme-secondary)); }
.today.done { color: rgb(var(--v-theme-success)); }
</style>

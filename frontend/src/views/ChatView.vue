<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { api, session } from '../api'
import { shrink } from '../photo'
import ChatRoom from '../components/ChatRoom.vue'

const props = defineProps({ id: [String, Number] })
const base = `/groups/${props.id}/chat`
const group = ref(null)
const canModerate = ref(false)
const coachOn = ref(false)
const muted = ref(false)
const coachTyping = ref(false)
const nudging = ref(false)
const streak = ref(null)
const room = ref(null)
const fileInput = ref(null)
let typingTimer = null
let streakPoll = null

const myId = computed(() => session.user?.id)
const platesLeft = computed(() => (streak.value ? streak.value.today.need_photos - streak.value.today.photos : 0))
const runner = computed(() => ['owner', 'captain'].includes(group.value?.my_role))

async function loadStreak() {
  try { streak.value = await api(`/groups/${props.id}/streak`) } catch { /* not critical */ }
}
onMounted(async () => {
  loadStreak()
  streakPoll = setInterval(() => document.visibilityState === 'visible' && loadStreak(), 20000)
  group.value = await api('/groups/' + props.id).then((g) => g.group).catch(() => null) // the chat itself says what went wrong
})
onBeforeUnmount(() => {
  clearInterval(streakPoll)
  clearTimeout(typingTimer)
})

function take(r) {
  canModerate.value = r.can_moderate
  coachOn.value = r.coach_on
  muted.value = r.muted
}
function arrived(list) {
  if (list.some((m) => m.kind === 'cheer')) loadStreak()
  if (list.some((m) => !m.user_id)) coachTyping.value = false
}
function sent(m) {
  if (m.kind === 'photo') loadStreak()
  if (!coachOn.value || !(m.kind === 'photo' || /@coach/i.test(m.text))) return
  coachTyping.value = true
  clearTimeout(typingTimer)
  typingTimer = setTimeout(() => (coachTyping.value = false), 40000)
}
async function attempt(run) {
  try {
    await run()
  } catch (e) {
    room.value?.fail(e.message)
  }
}
function onPhoto(ev) {
  const file = ev.target.files?.[0]
  ev.target.value = ''
  if (file) attempt(async () => room.value.sendPhoto(await shrink(file)))
}
async function nudge() {
  nudging.value = true
  await attempt(async () => {
    room.value.add([await api(`/groups/${props.id}/nudge`, { method: 'POST' })])
    room.value.toBottom()
  })
  nudging.value = false
}
const setMuted = (v) => attempt(async () => { muted.value = (await api(base + '/mute', { method: 'PUT', body: { muted: v } })).muted })
const check = (m, what, done) => attempt(async () => {
  Object.assign(m, await api(`${base}/${m.id}/${what}`, { method: 'POST' }))
  done()
})
</script>

<template>
  <ChatRoom ref="room" :base="base" :leave="`/groups/${id}/presence`" :back="`/groups/${id}`" group :coach-typing="coachTyping" :can-delete="() => canModerate"
    :placeholder="coachOn ? 'Message… try @coach' : 'Message…'" @data="take" @arrived="arrived" @sent="sent">
    <template #head="{ here }">
      <RouterLink :to="`/groups/${id}`" class="title flex-grow-1">
        <h1 class="name text-truncate">{{ group?.name || 'Chat' }}</h1>
        <div class="text-caption text-truncate">{{ here.some((p) => p.typing) ? `${here.filter((p) => p.typing).map((p) => p.name).join(', ')} typing…` : here.length ? `${here.length} here now 👀` : 'Group chat' }}</div>
      </RouterLink>
      <v-icon v-if="muted" icon="mdi-bell-off-outline" size="20" aria-label="Muted" />
      <div v-if="streak" class="flame" :class="{ lit: streak.today.met }" :title="`Group streak: ${streak.group_streak} days`">🔥<b>{{ streak.group_streak }}</b></div>
      <v-menu>
        <template #activator="{ props: p }"><v-btn v-bind="p" icon="mdi-dots-vertical" variant="text" aria-label="Chat options" /></template>
        <v-list density="comfortable">
          <v-list-item :prepend-icon="muted ? 'mdi-bell-outline' : 'mdi-bell-off-outline'" :title="muted ? 'Unmute' : 'Mute notifications'" @click="setMuted(!muted)" />
          <v-list-item v-if="runner && coachOn" prepend-icon="mdi-bullhorn-outline" title="Nudge the group" subtitle="Coach Splash cheers everyone on" :disabled="nudging" @click="nudge" />
          <v-list-item prepend-icon="mdi-account-group" title="Group page" :to="`/groups/${id}`" />
        </v-list>
      </v-menu>
    </template>

    <template #strip>
      <div v-if="streak" class="strip" :class="{ met: streak.today.met }">
        <b v-if="streak.today.met">✅ Today's group streak is in! Keep it going tomorrow.</b>
        <template v-else>
          <span>{{ streak.today.kind === 'challenge' ? '✅' : '💧' }} <b>{{ streak.today.pct }}%</b>/{{ streak.today.need_pct }}%</span>
          <span>📸 <b>{{ streak.today.photos }}</b>/{{ streak.today.need_photos }} plates</span>
          <span class="text-truncate">{{ platesLeft > 0 ? `${platesLeft} more plate${platesLeft === 1 ? '' : 's'} needed` : 'Enough plates in!' }}</span>
        </template>
      </div>
    </template>

    <template #empty>
      <div class="text-center pa-6">
        <div class="text-h2 mb-2">💧📸</div>
        <div class="fun-title text-h6">Say hi to your squad!</div>
        <p class="text-body-2 text-medium-emphasis"><template v-if="coachOn">Snap your plate with the camera button. Coach Splash will have something to say about it 😄 Ask anything with <b>@coach</b>.</template><template v-else>Chat, cheer each other on, and share your plates 📸</template></p>
      </div>
    </template>

    <template #tools>
      <v-btn icon="mdi-camera" color="primary" variant="tonal" height="44" width="44" aria-label="Send a meal photo" title="Meal photos are checked before anyone sees them" @click="fileInput.click()" />
      <input ref="fileInput" type="file" accept="image/*" hidden @change="onPhoto" />
    </template>

    <template #actions="{ m, done }">
      <v-list-item v-if="m.reported && canModerate" prepend-icon="mdi-check" title="It's fine, show it" @click="check(m, 'keep', done)" />
      <v-list-item v-if="m.user_id !== myId && !m.reported" prepend-icon="mdi-flag-outline" title="Report" subtitle="Hides it until the owner or a captain checks it" @click="check(m, 'report', done)" />
    </template>
  </ChatRoom>
</template>

<style scoped>
.title { min-width: 0; color: inherit; text-decoration: none; }
.name { font-size: 20px; line-height: 1.2; font-weight: 600; }
.flame { display: flex; align-items: center; gap: 2px; background: rgba(255, 255, 255, .2); border-radius: 99px; padding: 2px 10px; font-size: 17px; }
.flame.lit { background: #fff; color: #b23c17; }
.strip { display: flex; justify-content: center; gap: 14px; padding: 5px 12px; font-size: 12.5px; background: #fff4d6; color: #5a4300; border-bottom: 1px solid #ffd166; white-space: nowrap; overflow: hidden; }
.strip.met { background: #e3f6f3; color: #134e48; border-color: #8fd3c8; }
</style>

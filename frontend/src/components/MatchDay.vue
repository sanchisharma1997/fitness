<script setup>
// On a group page: what's coming up, who's in, and for the owner or a captain a way to set it.
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { api } from '../api'
import { chime } from '../fun'
import MatchFace from './MatchFace.vue'
import MatchForm from './MatchForm.vue'
import PersonAvatar from './PersonAvatar.vue'

const props = defineProps({ groupId: [String, Number] })
const data = ref(null)
const error = ref('')
const formError = ref('')
const busy = ref(false)
const form = ref(false)
const editing = ref(null)
const removing = ref(null)
let request = 0
let poll
const base = `/groups/${props.groupId}/matches`
const PARTS = [{ v: 'in', t: 'In' }, { v: 'maybe', t: 'Maybe' }, { v: 'out', t: 'Out' }, { v: null, t: 'Not said yet' }]
const parts = (m) => PARTS.map((p) => ({ ...p, people: m.people.filter((x) => x.answer === p.v) })).filter((p) => p.people.length)

async function load() {
  const me = ++request
  const r = await api(base).catch(() => null) // the rest of the page still works
  if (r && me === request) data.value = r
}
onMounted(() => {
  load()
  poll = setInterval(() => document.visibilityState === 'visible' && !busy.value && load(), 20000)
})
onBeforeUnmount(() => clearInterval(poll))

async function change(where, path, method, body) {
  busy.value = true
  where.value = ''
  try {
    const r = await api(base + path, { method, body })
    request++ // an older look at the list must not undo this
    data.value = r
    return true
  } catch (e) {
    where.value = e.message
  } finally {
    busy.value = false
  }
}
async function answer(m, a) {
  if ((await change(error, `/${m.id}/answer`, 'PUT', { answer: a })) && a === 'in') chime()
}
function open(m) {
  editing.value = m
  formError.value = ''
  form.value = true
}
async function save(body) {
  const m = editing.value
  if (await change(formError, m ? `/${m.id}` : '', m ? 'PUT' : 'POST', body)) form.value = false
}
async function remove() {
  const m = removing.value
  removing.value = null
  await change(error, `/${m.id}`, 'DELETE')
}
</script>

<template>
  <div v-if="data && (data.matches.length || data.can_run)" class="wrap">
    <v-alert v-if="error" type="error" variant="tonal" rounded="lg" closable @click:close="error = ''">{{ error }}</v-alert>
    <v-card v-for="m in data.matches" :key="m.id" class="chunky pa-5" elevation="0">
      <MatchFace :m="m" ask :busy="busy" @answer="(a) => answer(m, a)" />
      <dl class="who">
        <div v-for="p in parts(m)" :key="p.t">
          <dt>{{ p.t }} <b>{{ p.people.length }}</b></dt>
          <dd><span v-for="x in p.people" :key="x.id" class="pchip"><PersonAvatar :person="x" :size="26" />{{ x.is_me ? 'You' : x.name }}</span></dd>
        </div>
      </dl>
      <div v-if="data.can_run" class="d-flex flex-wrap ga-2 mt-3">
        <v-btn variant="tonal" size="small" prepend-icon="mdi-pencil" @click="open(m)">Change</v-btn>
        <v-btn variant="text" size="small" color="error" @click="removing = m">Call it off</v-btn>
      </div>
    </v-card>
    <v-card v-if="data.can_run && !data.matches.length" class="chunky pa-5" elevation="0">
      <div class="d-flex align-center ga-3">
        <span class="emoji" aria-hidden="true">🏆</span>
        <div>
          <h2 class="fun-title">What's the squad training for?</h2>
          <p class="text-body-2 mb-3">Set your next match, race or event, in any sport. Everyone gets a countdown and says if they're in.</p>
          <v-btn color="secondary" variant="flat" prepend-icon="mdi-calendar-star" @click="open(null)">Set a match</v-btn>
        </div>
      </div>
    </v-card>
    <v-btn v-else-if="data.can_run && data.can_add" variant="text" prepend-icon="mdi-plus" class="justify-self-start" @click="open(null)">Add another match or event</v-btn>

    <MatchForm v-model="form" :options="data" :value="editing" :usual="data.last_sport" :busy="busy" :error="formError" @save="save" />
    <v-dialog :model-value="!!removing" max-width="400" @update:model-value="removing = null">
      <v-card v-if="removing" class="pa-5">
        <h2 class="fun-title mb-2">Call off {{ removing.title }}?</h2>
        <p>It goes away for everyone, with their answers. People with notifications on are told.</p>
        <div class="d-flex"><v-btn variant="text" @click="removing = null">Keep it</v-btn><v-spacer /><v-btn color="error" variant="flat" @click="remove">Call it off</v-btn></div>
      </v-card>
    </v-dialog>
  </div>
</template>

<style scoped>
.wrap { display: grid; gap: 16px; grid-template-columns: minmax(0, 1fr); }
.emoji { font-size: 34px; line-height: 1; align-self: flex-start; }
.who { margin: 16px 0 0; display: grid; gap: 10px; }
.who dt { font-size: 14px; margin-bottom: 4px; }
.who dd { margin: 0; display: flex; flex-wrap: wrap; gap: 6px; }
.pchip { display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px 3px 4px; border-radius: 99px; background: rgb(var(--v-theme-surface-variant)); font-size: 14px; font-weight: 600; overflow-wrap: anywhere; }
</style>

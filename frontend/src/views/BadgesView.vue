<script setup>
// My achievements: what I've earned, what's next, and which ones my groups may see.
import { computed, onMounted, ref } from 'vue'
import { api, parseYmd } from '../api'
import { bloop } from '../fun'
import BadgeMedal from '../components/BadgeMedal.vue'
import BadgeParty from '../components/BadgeParty.vue'

const data = ref(null)
const error = ref('')
const open = ref(null)
const busy = ref(false)

onMounted(async () => {
  try { data.value = await api('/me/badges') } catch (e) { error.value = e.message }
})

const all = computed(() => data.value?.badges || [])
const sections = computed(() => [...new Set(all.value.map((b) => b.section))].map((name) => ({ name, badges: all.value.filter((b) => b.section === name) })))
const shown = computed(() => all.value.filter((b) => b.shown))
const full = computed(() => shown.value.length >= data.value.max_shown)
const share = (b) => b.value / b.target
// the closest ones that are already under way
const next = computed(() => all.value.filter((b) => !b.earned_on && b.value > 0).sort((a, b) => share(b) - share(a)).slice(0, 3))
const n = (v) => v.toLocaleString()
const count = (b) => `${n(b.value)} of ${n(b.target)} ${b.unit}`
const when = (d) => parseYmd(d).toLocaleDateString(undefined, { day: 'numeric', month: 'long', year: 'numeric' })

async function toggle(b) {
  error.value = ''
  busy.value = true
  try {
    b.shown = (await api(`/me/badges/${b.key}`, { method: 'PUT', body: { shown: !b.shown } })).shown
    if (b.shown) bloop(6)
    open.value = null
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <section class="band">
    <v-container class="narrow">
      <h1 class="fun-title">My badges</h1>
      <template v-if="data">
        <p class="mb-2 font-weight-bold">{{ data.earned }} of {{ all.length }} collected</p>
        <v-progress-linear :model-value="(data.earned / all.length) * 100" color="accent" bg-color="white" bg-opacity=".35" height="12" rounded aria-label="Badges collected" />
      </template>
    </v-container>
  </section>

  <v-container class="lift narrow d-grid">
    <v-alert v-if="error && !open" type="error" variant="tonal" rounded="lg" closable @click:close="error = ''">{{ error }}</v-alert>
    <template v-if="data">
      <v-card class="chunky pa-5" elevation="0">
        <h2 class="fun-title mb-1">What my groups see</h2>
        <div v-if="shown.length" class="d-flex flex-wrap ga-2 my-2">
          <v-chip v-for="b in shown" :key="b.key" size="large" closable :close-label="`Stop showing ${b.name}`" @click:close="toggle(b)">{{ b.emoji }}&nbsp; {{ b.name }}</v-chip>
        </div>
        <p class="text-body-2 text-medium-emphasis mb-0"><v-icon icon="mdi-lock" size="15" /> {{ shown.length ? 'Only these. The rest are just for you.' : `Nothing yet: badges are private. Tap one you've earned to show it. You can show ${data.max_shown}.` }}</p>
      </v-card>

      <v-card v-if="next.length" class="chunky pa-5" elevation="0">
        <h2 class="fun-title mb-2">On the way</h2>
        <button v-for="b in next" :key="b.key" type="button" class="nrow" @click="open = b">
          <BadgeMedal :emoji="b.emoji" :progress="share(b)" :size="56" />
          <span><b>{{ b.name }}</b><small>{{ b.how }}</small><small class="cnt">{{ count(b) }}</small></span>
        </button>
      </v-card>

      <v-card v-for="s in sections" :key="s.name" class="chunky pa-5" elevation="0">
        <div class="d-flex align-center mb-4"><h2 class="fun-title mb-0">{{ s.name }}</h2><v-spacer /><span class="text-body-2">{{ s.badges.filter((b) => b.earned_on).length }} of {{ s.badges.length }}</span></div>
        <div class="grid">
          <button v-for="b in s.badges" :key="b.key" type="button" class="cell" :class="{ got: b.earned_on }" :aria-label="`${b.name}, ${b.earned_on ? 'earned' : count(b)}`" @click="open = b; error = ''">
            <BadgeMedal :emoji="b.emoji" :earned="!!b.earned_on" :progress="share(b)" />
            <b>{{ b.name }}</b>
            <v-icon v-if="b.shown" icon="mdi-eye" size="16" class="eye" />
          </button>
        </div>
      </v-card>
    </template>
  </v-container>

  <v-dialog :model-value="!!open" max-width="380" @update:model-value="open = null; error = ''">
    <v-card v-if="open" class="pa-5 text-center">
      <BadgeMedal :emoji="open.emoji" :earned="!!open.earned_on" :progress="share(open)" :size="120" class="mx-auto mb-4" />
      <h2 class="fun-title">{{ open.name }}</h2>
      <p class="mb-2">{{ open.how }}</p>
      <p class="text-body-2 text-medium-emphasis mb-4">{{ open.earned_on ? `Earned ${when(open.earned_on)}. Yours to keep.` : count(open) }}</p>
      <template v-if="open.earned_on">
        <v-btn block size="large" :color="open.shown ? undefined : 'secondary'" :variant="open.shown ? 'tonal' : 'flat'" :prepend-icon="open.shown ? 'mdi-eye-off' : 'mdi-eye'" :loading="busy" :disabled="!open.shown && full" @click="toggle(open)">
          {{ open.shown ? 'Stop showing it' : 'Show it to my groups' }}
        </v-btn>
        <p v-if="!open.shown && full" class="text-body-2 mt-2 mb-0">You're already showing {{ data.max_shown }}. Take one down first.</p>
      </template>
      <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mt-3">{{ error }}</v-alert>
      <v-btn variant="text" class="mt-2" @click="open = null; error = ''">Close</v-btn>
    </v-card>
  </v-dialog>

  <BadgeParty v-if="data" :badges="data.new" :link="false" />
</template>

<style scoped>
.narrow { max-width: 640px; }
.d-grid { display: grid; gap: 18px; grid-template-columns: minmax(0, 1fr); }
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(88px, 1fr)); gap: 18px 8px; }
button.cell, button.nrow { background: none; border: 0; color: inherit; font: inherit; cursor: pointer; border-radius: 16px; }
.cell { position: relative; display: grid; justify-items: center; align-content: start; gap: 10px; padding: 6px 2px; text-align: center; line-height: 1.2; font-size: 14px !important; transition: transform .12s; }
.cell:hover { transform: translateY(-3px); }
.cell:not(.got) b { opacity: .75; }
.eye { position: absolute; top: 2px; right: 10px; }
.nrow { display: flex; align-items: center; gap: 14px; width: 100%; text-align: start; padding: 8px 0; }
.nrow span { display: grid; min-width: 0; }
.nrow small { font-size: 14px; }
.nrow .cnt { font-weight: 700; }
button:focus-visible { outline: 3px solid #ffb703; outline-offset: 2px; }
</style>

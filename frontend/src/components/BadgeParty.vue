<script setup>
// Celebrates badges the person hasn't been told about yet, then remembers that they have.
import { ref, watch } from 'vue'
import { api, session } from '../api'
import { chime } from '../fun'
import BadgeMedal from './BadgeMedal.vue'

const props = defineProps({ badges: { type: Array, default: () => [] }, link: { type: Boolean, default: true } })
const show = ref([])
watch(() => props.badges, (list) => {
  if (!list.length || show.value.length) return
  show.value = list
  chime()
  api('/me/badges/seen', { method: 'POST' }).catch(() => {}) // if this fails they just see it once more
}, { immediate: true })
</script>

<template>
  <v-dialog :model-value="show.length > 0" max-width="420" scrollable @update:model-value="show = []">
    <v-card class="pa-5 text-center card">
      <div class="drops" aria-hidden="true"><i v-for="n in 16" :key="n" :style="{ '--a': n * 22.5 + 'deg' }"></i></div>
      <h2 class="fun-title mb-1">{{ show.length === 1 ? 'New badge!' : `${show.length} new badges!` }}</h2>
      <p class="text-body-2 mb-4">Nice one, {{ session.user?.name }}.</p>
      <div class="list" :class="{ many: show.length > 1 }">
        <div v-for="(b, i) in show" :key="b.key" class="one" :style="{ animationDelay: Math.min(i, 8) * 90 + 'ms' }">
          <BadgeMedal :emoji="b.emoji" earned :size="show.length === 1 ? 120 : 76" class="mx-auto" />
          <div class="fun-title mt-3" :class="{ 'text-h5': show.length === 1 }">{{ b.name }}</div>
          <div v-if="show.length === 1" class="text-body-2 mt-1">{{ b.how }}</div>
        </div>
      </div>
      <div class="d-flex flex-wrap justify-center ga-2 mt-6">
        <v-btn v-if="link" variant="text" to="/badges" @click="show = []">See my badges</v-btn>
        <v-btn color="secondary" @click="show = []">Yay!</v-btn>
      </div>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.card { position: relative; }
.list.many { display: grid; grid-template-columns: repeat(auto-fit, minmax(96px, 1fr)); gap: 18px 10px; max-height: 50vh; overflow-y: auto; padding: 4px 2px 8px; }
.one { animation: land .5s cubic-bezier(.3, 1.6, .5, 1) backwards; }
.drops { position: absolute; left: 50%; top: 120px; pointer-events: none; }
.drops i { position: absolute; width: 12px; height: 16px; border-radius: 50% 50% 50% 50% / 60% 60% 40% 40%; background: #1aa7ec; opacity: 0; animation: burst 1.1s ease-out; }
.drops i:nth-child(3n) { background: #ffb703; }
.drops i:nth-child(4n) { background: #ff6b4a; }
@keyframes burst { from { opacity: 1; transform: rotate(var(--a)); } to { transform: rotate(var(--a)) translateY(-190px) scale(.4); opacity: 0; } }
@keyframes land { from { transform: scale(0) rotate(-30deg); opacity: 0; } }
</style>

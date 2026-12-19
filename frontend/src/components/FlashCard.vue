<script setup>
import { onMounted, ref } from 'vue'
import { api } from '../api'
import { todayYmd } from '../clock'

const facts = ref([])
const i = ref(0)
const flipped = ref(false)

onMounted(async () => {
  try {
    facts.value = await api('/facts')
    const [y, m, d] = todayYmd().split('-').map(Number)
    i.value = (y * 366 + (m - 1) * 31 + d) % facts.value.length // a new card each day
  } catch {
    facts.value = []
  }
})
function next() {
  flipped.value = false
  setTimeout(() => (i.value = (i.value + 1) % facts.value.length), 180)
}
</script>

<template>
  <div v-if="facts.length" class="wrap">
    <div class="card3d" :class="{ flipped }" role="button" tabindex="0" :aria-label="flipped ? 'Show question' : 'Flip to see the answer'"
      @click="flipped = !flipped" @keydown.enter.space.prevent="flipped = !flipped">
      <div class="face front">
        <div class="tag"><v-icon icon="mdi-cards-outline" size="16" /> Water fact</div>
        <p class="q">{{ facts[i].q }}</p>
        <div class="hint"><v-icon icon="mdi-gesture-tap" size="16" /> Tap to flip</div>
      </div>
      <div class="face back">
        <div class="tag"><v-icon icon="mdi-lightbulb-on-outline" size="16" /> Answer</div>
        <p class="a">{{ facts[i].a }}</p>
        <div class="hint">Tap to flip back</div>
      </div>
    </div>
    <v-btn variant="text" size="small" append-icon="mdi-arrow-right" class="mt-1" @click="next">Next fact</v-btn>
  </div>
</template>

<style scoped>
.wrap { text-align: center; }
.card3d { position: relative; height: 170px; perspective: 900px; cursor: pointer; }
.face {
  position: absolute; inset: 0; border-radius: 22px; padding: 18px; display: flex; flex-direction: column;
  justify-content: space-between; backface-visibility: hidden; transition: transform .5s cubic-bezier(.3, 1.3, .5, 1);
  border: 3px dashed #ffb703;
}
.front { background: rgb(var(--v-theme-surface)); }
.back { background: #ffb703; color: #3a2a00; transform: rotateY(180deg); border-style: solid; }
.flipped .front { transform: rotateY(-180deg); }
.flipped .back { transform: rotateY(0); }
.tag { font-weight: 800; font-size: 13px; color: rgb(var(--v-theme-secondary)); }
.back .tag { color: #3a2a00; }
.q { font: 600 20px/1.25 Fredoka, sans-serif; margin: 0; }
.a { font-size: 16px; line-height: 1.45; margin: 0; font-weight: 600; }
.hint { font-size: 12px; opacity: .7; }
</style>

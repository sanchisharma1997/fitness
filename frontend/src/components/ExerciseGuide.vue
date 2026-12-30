<script setup>
// All the exercises with a drawing. Tap one to see how it's done.
import { computed, ref } from 'vue'
import { EXERCISES } from '../exercises'
import ExerciseFigure from './ExerciseFigure.vue'
import HowTo from './HowTo.vue'

const names = Object.keys(EXERCISES)
const search = ref('')
const all = ref(false)
const showing = ref(null)
const found = computed(() => {
  const words = (search.value || '').toLowerCase().split(/\s+/).filter(Boolean)
  return names.filter((n) => words.every((w) => `${n} ${EXERCISES[n].works}`.toLowerCase().includes(w)))
})
const shown = computed(() => (all.value || search.value ? found.value : found.value.slice(0, 6)))
</script>

<template>
  <v-card class="chunky pa-5" elevation="0">
    <h2 class="fun-title mb-1">How to do it</h2>
    <p class="text-body-2 text-medium-emphasis mb-3">{{ names.length }} exercises, step by step.</p>
    <v-text-field v-if="all || search" v-model="search" placeholder="Search, like &quot;row&quot; or &quot;back&quot;" aria-label="Search exercises" prepend-inner-icon="mdi-magnify" clearable hide-details class="mb-3" />
    <div class="grid">
      <button v-for="n in shown" :key="n" type="button" class="ex" @click="showing = n">
        <ExerciseFigure :exercise="EXERCISES[n]" still end /><span>{{ n }}</span>
      </button>
    </div>
    <p v-if="!shown.length" class="text-body-2 mb-0">Nothing found. Try a body part, like "legs" or "arms".</p>
    <v-btn v-if="!search" variant="text" block class="mt-2" :append-icon="all ? 'mdi-chevron-up' : 'mdi-chevron-down'" @click="all = !all">{{ all ? 'Show fewer' : `See all ${names.length}` }}</v-btn>
    <HowTo v-model="showing" />
  </v-card>
</template>

<style scoped>
.grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(96px, 1fr)); gap: 8px; }
.ex { display: grid; gap: 4px; padding: 8px 6px 10px; border-radius: 16px; border: 2px solid rgba(var(--v-theme-primary), .3); background: transparent; color: inherit; font: 700 14px/1.2 Nunito, sans-serif; text-align: center; align-content: start; cursor: pointer; }
.ex span { overflow-wrap: anywhere; }
.ex:focus-visible { outline: 3px solid #ffb703; outline-offset: 2px; }
</style>

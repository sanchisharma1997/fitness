<script setup>
// How to do one exercise: a moving drawing, the steps and a tip. v-model is the exercise's name, or nothing.
import { computed } from 'vue'
import { EXERCISES } from '../exercises'
import ExerciseFigure from './ExerciseFigure.vue'

const name = defineModel({ type: String })
const e = computed(() => EXERCISES[name.value])
const calm = matchMedia('(prefers-reduced-motion: reduce)').matches // show start and finish side by side instead
const video = computed(() => 'https://www.youtube.com/results?search_query=' + encodeURIComponent(`how to ${name.value} proper form`))
</script>

<template>
  <v-dialog :model-value="!!name" max-width="440" scrollable @update:model-value="(v) => !v && (name = null)">
    <v-card v-if="e" class="pa-5">
      <v-card-text class="pa-0">
        <h2 class="fun-title mb-0">{{ name }}</h2>
        <p class="text-body-2 text-medium-emphasis mb-2">Works: {{ e.works }}</p>
        <div v-if="calm" class="two" role="img" :aria-label="`${name}: start and finish`"><ExerciseFigure :exercise="e" still snug /><ExerciseFigure :exercise="e" still end snug /></div>
        <ExerciseFigure v-else :key="name" :exercise="e" snug class="fig" :label="`Moving drawing of ${name}`" />
        <ol class="steps"><li v-for="s in e.steps" :key="s">{{ s }}</li></ol>
        <p class="tip"><span aria-hidden="true">💡</span> <span>{{ e.tip }}</span></p>
        <p class="text-caption text-medium-emphasis mb-0">New to this? Start light. Stop if something hurts.</p>
      </v-card-text>
      <div class="d-flex mt-3">
        <v-btn variant="text" prepend-icon="mdi-youtube" :href="video" target="_blank" rel="noopener">Find a video</v-btn>
        <v-spacer />
        <v-btn color="secondary" variant="flat" @click="name = null">Got it</v-btn>
      </div>
    </v-card>
  </v-dialog>
</template>

<style scoped>
.fig { max-width: 260px; margin: 0 auto; }
.two { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
.steps { padding-left: 1.3em; margin: 10px 0 12px; }
.steps li { margin-bottom: 6px; }
.tip { display: flex; gap: 8px; background: rgb(var(--v-theme-surface-variant)); border-radius: 14px; padding: 10px 12px; }
</style>

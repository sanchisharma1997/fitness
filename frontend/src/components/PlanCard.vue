<script setup>
// My plan from the coach, on the Training page: today's move, or the way to get a plan.
import { ref } from 'vue'
import { api } from '../api'

const plan = ref(null)
api('/me/plan').then((p) => (plan.value = p)).catch(() => {}) // not critical: the page works without it
</script>

<template>
  <v-card v-if="plan?.coach_on" class="chunky sun pa-4" elevation="0" to="/plan">
    <div class="d-flex align-center ga-3">
      <span class="text-h4" aria-hidden="true">🗓️</span>
      <div class="flex-grow-1" style="min-width: 0">
        <template v-if="plan.plan">
          <div class="text-caption font-weight-bold">Day {{ plan.day_number }} · {{ plan.plan.title }}</div>
          <div class="fun-title text-h6">{{ plan.paused ? 'Training is paused. Rest up.' : plan.rest ? 'Today: your planned rest day' : `Today: ${plan.today_move.activity}${plan.today_move.minutes ? ` · ${plan.today_move.minutes} min` : ''}` }}</div>
        </template>
        <template v-else-if="plan.next">
          <div class="text-caption font-weight-bold">Starts {{ new Date(plan.next.started_on + 'T12:00').toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'short' }) }}</div>
          <div class="fun-title text-h6">{{ plan.next.title }}</div>
        </template>
        <template v-else>
          <div class="fun-title text-h6">Get a plan</div>
          <div class="text-body-2">The coach writes 3 plans that fit you. Pick one!</div>
        </template>
      </div>
      <v-icon icon="mdi-chevron-right" />
    </div>
  </v-card>
</template>

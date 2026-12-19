<script setup>
// One match, event or big day: the countdown, what it is, and (for a group's match) in, maybe or out.
import { computed } from 'vue'
import { parseYmd } from '../api'

const props = defineProps({ m: { type: Object, required: true }, sub: String, ask: Boolean, paused: Boolean, busy: Boolean })
defineEmits(['answer'])
const ANSWERS = [{ v: 'in', t: "I'm in", e: '🙌' }, { v: 'maybe', t: 'Maybe', e: '🤔' }, { v: 'out', t: "I'm out", e: '👋' }]
const date = computed(() => parseYmd(props.m.day).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' }))
const tip = computed(() => {
  if (props.m.my_answer === 'out') return ''
  return props.paused ? "Your training is paused, so rest comes first. It's fine to sit this one out." : props.m.tip
})
</script>

<template>
  <div>
    <div class="head">
      <div class="days" :class="{ soon: m.days_left <= 1 }">
        <template v-if="m.days_left > 1"><b>{{ m.days_left }}</b><span>days</span></template>
        <b v-else class="word">{{ m.days_left ? 'Tomorrow' : 'Today!' }}</b>
      </div>
      <div style="min-width: 0">
        <div v-if="sub" class="text-body-2 font-weight-bold sub">{{ sub }}</div>
        <h2 class="fun-title name">{{ m.title }}</h2>
        <div class="text-body-2">{{ m.emoji }} {{ m.kind_name }} · {{ date }}</div>
      </div>
    </div>
    <p v-if="m.note" class="mt-3 mb-0 note">📍 {{ m.note }}</p>
    <p class="text-body-2 mt-3 mb-0"><b>{{ m.focus_emoji }} Training focus: {{ m.focus_name }}.</b> {{ tip }}</p>
    <div v-if="ask" class="ask" role="group" :aria-label="`Are you playing ${m.title}?`">
      <button v-for="a in ANSWERS" :key="a.v" type="button" :class="[a.v, { on: m.my_answer === a.v }]" :aria-pressed="m.my_answer === a.v" :disabled="busy" @click="$emit('answer', a.v)">
        <span aria-hidden="true">{{ a.e }}</span> {{ a.t }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.head { display: grid; grid-template-columns: auto minmax(0, 1fr); gap: 14px; align-items: center; }
.days { min-width: 78px; min-height: 78px; padding: 8px 10px; border-radius: 20px; background: rgba(var(--v-theme-primary), .2); display: grid; place-content: center; text-align: center; }
.days b { font: 700 34px/1 Fredoka, sans-serif; }
.days .word { font-size: 17px; }
.days span { font-weight: 700; font-size: 13px; }
.days.soon { background: #ffb703; color: #3a2a00; }
.name { overflow-wrap: anywhere; line-height: 1.2; }
.sub, .note { overflow-wrap: anywhere; }
.ask { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; margin-top: 14px; }
.ask button { min-height: 48px; border-radius: 14px; border: 2px solid rgba(var(--v-theme-primary), .35); background: transparent; color: inherit; font: 700 15px Nunito, sans-serif; cursor: pointer; }
.ask button.on.in { background: #7ddf9a; border-color: #7ddf9a; color: #06351a; }
.ask button.on.maybe { background: #ffd166; border-color: #ffd166; color: #3a2a00; }
.ask button.on.out { background: rgb(var(--v-theme-surface-variant)); border-color: rgb(var(--v-theme-on-surface)); }
.ask button:focus-visible { outline: 3px solid #ffb703; outline-offset: 2px; }
</style>

<script setup>
// Tick the people to add to a group. v-model is the list of their ids.
import { computed, ref } from 'vue'
import PersonAvatar from './PersonAvatar.vue'

const props = defineProps({ people: { type: Array, required: true } })
const picked = defineModel({ type: Array, default: () => [] })
const find = ref('')
const shown = computed(() => props.people.filter((p) => p.name.toLowerCase().includes(find.value.trim().toLowerCase())))
function toggle(p) {
  picked.value = picked.value.includes(p.id) ? picked.value.filter((id) => id !== p.id) : [...picked.value, p.id]
}
</script>

<template>
  <div>
    <v-text-field v-if="people.length > 8" v-model="find" label="Find someone" prepend-inner-icon="mdi-magnify" density="compact" hide-details clearable class="mb-2" @click:clear="find = ''" />
    <div class="faces" role="group" aria-label="My people">
      <button v-for="p in shown" :key="p.id" type="button" class="face" :class="{ on: picked.includes(p.id) }" :aria-pressed="picked.includes(p.id)" :disabled="p.left" @click="toggle(p)">
        <span class="pic"><PersonAvatar :person="p" :size="48" /><v-icon v-if="picked.includes(p.id)" icon="mdi-check-circle" color="secondary" size="22" class="tick" /></span>
        <b>{{ p.name }}</b>
        <small v-if="p.left">Left this group</small>
      </button>
    </div>
    <p v-if="people.some((p) => p.left)" class="text-body-2 text-medium-emphasis mt-2 mb-0">Someone who left can come back with the group's link.</p>
  </div>
</template>

<style scoped>
.faces { display: grid; grid-template-columns: repeat(auto-fill, minmax(88px, 1fr)); gap: 8px; max-height: 280px; overflow-y: auto; padding: 2px; }
.face { display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 10px 4px; border-radius: 16px; border: 2px solid transparent; background: rgba(var(--v-theme-primary), .08); color: inherit; min-width: 0; }
.face b { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 14px; }
.face small { opacity: .75; line-height: 1.1; }
.face.on { border-color: rgb(var(--v-theme-secondary)); background: rgba(var(--v-theme-secondary), .12); }
.face:disabled { opacity: .5; }
.pic { position: relative; }
.tick { position: absolute; right: -6px; bottom: -4px; background: rgb(var(--v-theme-surface)); border-radius: 50%; }
</style>

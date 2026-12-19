<script setup>
defineProps({ person: { type: Object, required: true }, size: { type: Number, default: 40 } })
</script>

<template>
  <v-avatar :color="person.color" :size="size">
    <v-img v-if="person.picture" :src="person.picture" referrerpolicy="no-referrer" alt="" />
    <span v-else class="fun-title text-white" :style="{ fontSize: size * 0.45 + 'px' }">{{ person.name[0].toUpperCase() }}</span>
  </v-avatar>
</template>

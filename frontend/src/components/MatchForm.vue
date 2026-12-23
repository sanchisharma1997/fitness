<script setup>
// Set or change a group's match, or my own big day (own). The parent saves it and closes this.
import { computed, reactive, watch } from 'vue'
import { addDays, parseYmd } from '../api'

const props = defineProps({ options: { type: Object, required: true }, value: Object, own: Boolean, busy: Boolean, error: String, usual: String })
const show = defineModel({ type: Boolean })
const emit = defineEmits(['save'])
const form = reactive({ title: '', sport: '', focus: 'all', day: '', note: '' })
watch(show, (on) => {
  if (!on) return
  const v = props.value
  Object.assign(form, { title: v?.title || '', sport: v?.sport || props.usual || '', focus: v?.focus || 'all', day: v?.day || '', note: v?.note || '' })
})

const last = computed(() => addDays(props.options.today, props.options.max_ahead))
const dayOk = computed(() => /^\d{4}-\d{2}-\d{2}$/.test(form.day) && form.day >= props.options.today && form.day <= last.value)
const left = computed(() => Math.round((parseYmd(form.day) - parseYmd(props.options.today)) / 864e5))
const hint = computed(() => (!dayOk.value ? 'Up to a year ahead' : left.value === 0 ? 'Today' : left.value === 1 ? 'Tomorrow' : `${left.value} days from now`))
const emojis = computed(() => Object.fromEntries(props.options.sports.map((s) => [s.name, s.emoji])))
const sport = computed(() => (typeof form.sport === 'string' ? form.sport : '').replace(/\s+/g, ' ').trim())
const sportOk = computed(() => sport.value.length >= 2)
const moved = computed(() => !props.own && props.value && form.day !== props.value.day)
function save() {
  const body = { title: form.title.trim(), sport: sport.value, focus: form.focus, day: form.day }
  emit('save', props.own ? body : { ...body, note: form.note.trim() })
}
</script>

<template>
  <v-dialog v-model="show" max-width="480" scrollable>
    <v-card>
      <v-card-text class="pa-5">
        <h2 class="fun-title mb-3">{{ own ? 'My big day' : value ? 'Change the match' : 'Set a match or event' }}</h2>
        <v-text-field v-model="form.title" label="What is it?" :placeholder="own ? 'e.g. My first 10 km' : 'e.g. Saturday final'" maxlength="60" class="mb-1" />
        <v-combobox v-model="form.sport" :items="options.sports.map((s) => s.name)" label="Sport" placeholder="Pick one or type your own" hint="Any sport: pick it or type it" persistent-hint maxlength="40" class="mb-4">
          <template #item="{ props: p, item }"><v-list-item v-bind="p"><template #prepend><span class="mr-3" aria-hidden="true">{{ emojis[item.raw] }}</span></template></v-list-item></template>
        </v-combobox>
        <v-text-field v-model="form.day" type="date" label="Date" :min="options.today" :max="last" :hint="hint" persistent-hint class="mb-4" />
        <div class="mb-4">
          <div class="font-weight-bold mb-2">Training focus until then</div>
          <div class="d-flex flex-wrap ga-2" role="group" aria-label="Training focus until then">
            <v-chip v-for="o in options.focuses" :key="o.key" :color="form.focus === o.key ? 'secondary' : undefined" :variant="form.focus === o.key ? 'flat' : 'outlined'" :aria-pressed="form.focus === o.key" @click="form.focus = o.key">{{ o.emoji }}&nbsp;{{ o.name }}</v-chip>
          </div>
        </div>
        <v-textarea v-if="!own" v-model="form.note" label="When and where to meet (optional)" placeholder="e.g. Ground by 7 am, bring water" maxlength="300" rows="2" auto-grow hide-details />
        <p v-if="own" class="text-body-2 mb-0"><v-icon icon="mdi-lock" size="16" /> Only you can see this.</p>
        <p v-else-if="moved" class="text-body-2 mt-3 mb-0">You're moving the date, so everyone will be asked again.</p>
        <p v-else-if="!value" class="text-body-2 mt-3 mb-0">Everyone in the group sees it and can say in, maybe or out.</p>
        <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mt-3">{{ error }}</v-alert>
      </v-card-text>
      <v-card-actions class="px-5 pb-4">
        <v-btn variant="text" @click="show = false">Cancel</v-btn>
        <v-spacer />
        <v-btn color="secondary" variant="flat" :loading="busy" :disabled="!form.title.trim() || !dayOk || !sportOk" @click="save">Save</v-btn>
      </v-card-actions>
    </v-card>
  </v-dialog>
</template>

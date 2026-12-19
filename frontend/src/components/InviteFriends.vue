<script setup>
// My own invite link: anyone who opens it can sign in with their Google account.
import { onMounted, reactive, ref } from 'vue'
import QRCode from 'qrcode'
import { api } from '../api'
import { APP_NAME } from '../brand'

const link = ref('')
const qr = ref('')
const error = ref('')
const asking = ref(false)
const busy = ref(false)
const snack = reactive({ show: false, text: '' })
const toast = (text) => Object.assign(snack, { show: true, text })
const text = `Join me on ${APP_NAME}!`

onMounted(async () => {
  try {
    link.value = (await api('/me/invite-link')).link
  } catch (e) {
    error.value = e.message
  }
})
async function share() {
  if (navigator.share) {
    try {
      await navigator.share({ title: APP_NAME, text, url: link.value })
      return
    } catch (e) {
      if (e.name === 'AbortError') return
    }
  }
  try {
    await navigator.clipboard.writeText(`${text} ${link.value}`)
    toast('Link copied! Paste it in WhatsApp or anywhere.')
  } catch {
    toast("Couldn't copy. Long-press the link to copy it.")
  }
}
async function toggleQr() {
  qr.value = qr.value ? '' : await QRCode.toDataURL(link.value, { width: 240, margin: 1, color: { dark: '#0b2533', light: '#ffffff' } })
}
async function newLink() {
  busy.value = true
  try {
    link.value = (await api('/me/invite-link/new', { method: 'POST' })).link
    qr.value = ''
    toast('Fresh link ready')
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
    asking.value = false
  }
}
</script>

<template>
  <v-card class="chunky pa-5" elevation="0">
    <h2 class="fun-title mb-1">Invite friends</h2>
    <p class="text-medium-emphasis text-body-2">Anyone with your link can sign in with their Google account. To bring someone straight into a group, share that group's link instead.</p>
    <v-alert v-if="error" type="error" variant="tonal" density="compact" rounded="lg" class="mb-3">{{ error }}</v-alert>
    <template v-if="link">
      <v-sheet rounded="lg" color="surface-variant" class="linkbox pa-3 mb-3 text-body-2">{{ link }}</v-sheet>
      <div class="d-flex flex-wrap ga-2">
        <v-btn color="primary" variant="flat" prepend-icon="mdi-share-variant" @click="share">Share link</v-btn>
        <v-btn color="primary" variant="tonal" prepend-icon="mdi-qrcode" @click="toggleQr">{{ qr ? 'Hide code' : 'QR code' }}</v-btn>
        <v-btn variant="text" prepend-icon="mdi-refresh" @click="asking = true">New link</v-btn>
      </div>
      <div v-if="qr" class="text-center mt-4"><img :src="qr" alt="QR code for my invite link" width="240" height="240" class="qr" /></div>
    </template>

    <v-dialog v-model="asking" max-width="400">
      <v-card class="pa-5">
        <h2 class="fun-title mb-2">Make a new link?</h2>
        <p>The old link and QR code will stop working. Friends who already joined stay in.</p>
        <div class="d-flex mt-3"><v-btn variant="text" @click="asking = false">Cancel</v-btn><v-spacer /><v-btn color="secondary" :loading="busy" @click="newLink">New link</v-btn></div>
      </v-card>
    </v-dialog>
    <v-snackbar v-model="snack.show" timeout="2500" rounded="pill" location="top" color="success"><b>{{ snack.text }}</b></v-snackbar>
  </v-card>
</template>

<style scoped>
.linkbox { overflow-wrap: anywhere; user-select: all; }
.qr { border-radius: 16px; max-width: 100%; }
</style>

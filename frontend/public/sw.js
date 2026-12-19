// Shows notifications when the app is closed. It stores nothing and never touches the pages themselves.
self.addEventListener('install', () => self.skipWaiting())
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()))

const windows = () => self.clients.matchAll({ type: 'window', includeUncontrolled: true })

self.addEventListener('push', (e) => {
  let d = {}
  try { d = e.data.json() } catch { /* show something anyway */ }
  e.waitUntil((async () => {
    const open = await windows()
    if (open.some((w) => w.focused && new URL(w.url).pathname === d.url)) return // they're already reading it
    await self.registration.showNotification(d.title || 'New message', {
      body: d.body || '', tag: d.tag || 'news', renotify: true, icon: '/icon-192.png', badge: '/badge-96.png', data: { url: d.url || '/messages' },
    })
  })())
})

self.addEventListener('notificationclick', (e) => {
  e.notification.close()
  const url = e.notification.data.url
  e.waitUntil((async () => {
    const [win] = await windows()
    if (!win) return self.clients.openWindow(url)
    await win.focus()
    win.postMessage({ open: url })
  })())
})

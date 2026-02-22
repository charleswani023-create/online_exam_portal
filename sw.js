self.addEventListener('install', (e) => {
  console.log('ExamPortal Service Worker Installed');
});

self.addEventListener('fetch', (e) => {
  // This allows the app to load content over the network
  e.respondWith(fetch(e.request));
});
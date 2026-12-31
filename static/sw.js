const CACHE_NAME = 'kariyer-sinav-v7';
const STATIC_ASSETS = [
  '/static/css/extracted.css',
  '/static/css/style.css',
  '/static/css/ana_sayfa.css',
  '/static/css/ogrenci_kayit.css',
  '/static/css/ogrenci_portali.css',
  '/static/css/ogrenci_profili.css',
  '/static/css/exam_score.css',
  '/static/css/ogretmen_panel.css',
  '/static/css/veli_panel.css',
  '/static/css/lgs_skill_gaps.css',
  '/static/css/ders_programi.css',
  '/static/css/obp_liseler.css',
  '/static/css/lise_secimi.css',
  '/static/img/icon-192.png',
  '/static/img/icon-512.png'
];

self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => cache.addAll(STATIC_ASSETS)).catch(() => null)
  );
  self.skipWaiting();
});

self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k)))
    )
  );
  self.clients.claim();
});

self.addEventListener('fetch', (event) => {
  if (event.request.method !== 'GET') return;
  const url = new URL(event.request.url);
  if (url.pathname.startsWith('/static/')) {
    event.respondWith(
      fetch(event.request)
        .then((resp) => {
          if (resp && resp.status === 200) {
            const clone = resp.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(event.request, clone));
          }
          return resp;
        })
        .catch(() => caches.match(event.request))
    );
  }
});

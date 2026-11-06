// Candidora Service Worker
// Provides offline support and caching for PWA

// Bump this whenever the application shell/theme changes so installed PWAs do
// not keep serving stale CSS and JavaScript after a deployment.
const CACHE_NAME = 'candidora-v3';
const STATIC_ASSETS = [
  '/',
  '/index.html',
  '/manifest.json',
];

const CACHE_STRATEGIES = {
  // Static assets - cache first
  static: 'cache-first',
  // Images - cache first with stale-while-revalidate
  images: 'stale-while-revalidate',
  // Fonts - cache first
  fonts: 'cache-first',
};

// Install event - cache static assets
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME)
      .then((cache) => {
        console.log('[SW] Caching static assets');
        return cache.addAll(STATIC_ASSETS);
      })
      .then(() => self.skipWaiting())
  );
});

// Activate event - clean up old caches
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((cacheNames) => {
      return Promise.all(
        cacheNames
          .filter((name) => name.startsWith('candidora-') && name !== CACHE_NAME)
          .map((name) => caches.delete(name))
      );
    }).then(() => self.clients.claim())
  );
});

// Fetch event - implement caching strategies
self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);
  
  // Skip non-GET requests
  if (request.method !== 'GET') {
    return;
  }
  
  // Skip chrome-extension and other non-http schemes
  if (!url.protocol.startsWith('http')) {
    return;
  }

  // Cache Storage is shared by every account using this browser profile. API
  // responses can contain private workspace data, so always leave them to the
  // browser network stack and the server's normal authentication handling.
  const isPrivateTransport =
    url.pathname === '/api' ||
    url.pathname.startsWith('/api/') ||
    url.pathname === '/ws' ||
    url.pathname.startsWith('/ws/');
  if (url.origin !== self.location.origin || isPrivateTransport) {
    return;
  }
  
  // Determine cache strategy based on request type
  const isImageRequest = request.destination === 'image' || 
    /\.(png|jpg|jpeg|gif|webp|svg|ico)$/i.test(url.pathname);
  const isFontRequest = request.destination === 'font' ||
    /\.(woff|woff2|ttf|eot)$/i.test(url.pathname);
  const isNavigation = request.mode === 'navigate';
  const isStaticAsset = /\.(js|css|json|txt|xml)$/i.test(url.pathname);
  
  let strategy;
  if (isNavigation) {
    strategy = 'network-first';
  } else if (isImageRequest) {
    strategy = 'stale-while-revalidate';
  } else if (isFontRequest) {
    strategy = 'cache-first';
  } else if (isStaticAsset) {
    strategy = 'cache-first';
  } else {
    strategy = 'network-first';
  }
  
  event.respondWith(handleRequest(request, strategy));
});

async function handleRequest(request, strategy) {
  const cache = await caches.open(CACHE_NAME);
  
  switch (strategy) {
    case 'cache-first':
      return cacheFirst(request, cache);
    case 'network-first':
      return networkFirst(request, cache);
    case 'stale-while-revalidate':
      return staleWhileRevalidate(request, cache);
    case 'network-only':
      return fetch(request);
    default:
      return networkFirst(request, cache);
  }
}

// Cache first - serve from cache, fallback to network
async function cacheFirst(request, cache) {
  const cached = await cache.match(request);
  if (cached) {
    return cached;
  }
  
  try {
    const response = await fetch(request);
    if (response.ok) {
      cache.put(request, response.clone());
    }
    return response;
  } catch (error) {
    return new Response('Offline', { status: 503 });
  }
}

// Network first - try network, fallback to cache
async function networkFirst(request, cache) {
  try {
    const response = await fetch(request);
    if (response.ok) {
      cache.put(request, response.clone());
    }
    return response;
  } catch (error) {
    const cached = await cache.match(request) ||
      (request.mode === 'navigate' && (await cache.match('/index.html') || await cache.match('/')));
    if (cached) {
      return cached;
    }
    return new Response('Offline', { status: 503 });
  }
}

// Stale while revalidate - serve cached immediately, update in background
async function staleWhileRevalidate(request, cache) {
  const cached = await cache.match(request);
  
  const fetchPromise = fetch(request).then((response) => {
    if (response.ok) {
      cache.put(request, response.clone());
    }
    return response;
  }).catch(() => cached);
  
  return cached || fetchPromise;
}

// Background sync for offline actions
self.addEventListener('sync', (event) => {
  if (event.tag === 'sync-notifications') {
    event.waitUntil(syncNotifications());
  } else if (event.tag === 'sync-applications') {
    event.waitUntil(syncApplications());
  }
});

async function syncNotifications() {
  // Sync pending notifications when online
  console.log('[SW] Syncing notifications');
}

async function syncApplications() {
  // Sync pending applications when online
  console.log('[SW] Syncing applications');
}

// Push notifications
self.addEventListener('push', (event) => {
  if (!event.data) return;
  
  const data = event.data.json();
  const options = {
    body: data.body,
    icon: '/icons/icon-192x192.svg',
    badge: '/icons/icon-72x72.svg',
    vibrate: [100, 50, 100],
    data: {
      url: data.url || '/',
    },
    actions: data.actions || [],
    requireInteraction: true,
  };
  
  event.waitUntil(
    self.registration.showNotification(data.title, options)
  );
});

// Notification click handler
self.addEventListener('notificationclick', (event) => {
  event.notification.close();
  
  const requestedUrl = new URL(event.notification.data?.url || '/', self.location.origin);
  const targetUrl = requestedUrl.origin === self.location.origin
    ? requestedUrl.href
    : `${self.location.origin}/`;
  
  event.waitUntil(
    clients.matchAll({ type: 'window', includeUncontrolled: true })
      .then((clients) => {
        // Try to focus existing window
        for (const client of clients) {
          if (client.url === targetUrl && 'focus' in client) {
            return client.focus();
          }
        }
        // Open new window
        return clients.openWindow(targetUrl);
      })
  );
});

// Periodic background sync (if supported)
self.addEventListener('periodicsync', (event) => {
  if (event.tag === 'check-updates') {
    event.waitUntil(checkForUpdates());
  }
});

async function checkForUpdates() {
  try {
    const response = await fetch('/api/health');
    if (response.ok) {
      const data = await response.json();
      // Notify clients of updates if any
      console.log('[SW] Update check complete');
    }
  } catch (error) {
    console.error('[SW] Update check failed:', error);
  }
}

// Message handling for communication with clients
self.addEventListener('message', (event) => {
  if (event.data === 'skipWaiting') {
    self.skipWaiting();
  }
  
  if (event.data === 'getCacheSize') {
    event.waitUntil(
      caches.open(CACHE_NAME).then(async (cache) => {
        const keys = await cache.keys();
        const size = keys.length;
        event.ports[0].postMessage({ cacheSize: size });
      })
    );
  }
  
  if (event.data === 'clearCache') {
    event.waitUntil(
      caches.delete(CACHE_NAME).then(() => {
        event.ports[0].postMessage({ success: true });
      })
    );
  }
});

console.log('[SW] Service worker loaded');

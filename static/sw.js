/**
 * 拓易云对账通 — Service Worker v2
 * 缓存策略：静态资源 Cache-First，HTML 页面 Network-First，API 不缓存
 */
const CACHE_NAME = 'bldbuy-recon-v2';
const STATIC_ASSETS = [
  '/',
  '/app',
  '/offline',
  '/static/css/style.css',
  '/static/js/main.js',
  '/static/js/xlsx.full.min.js',
  '/static/manifest.json',
  '/static/images/favicon.ico',
  '/static/images/favicon-32x32.png',
  '/static/images/android-chrome-192x192.png',
  '/static/images/android-chrome-512x512.png',
  '/static/images/maskable-512x512.png',
  '/static/images/apple-touch-icon.png',
  '/static/images/logo.png',
  '/static/fonts/fonts.css'
];

// ====== 安装：预缓存静态资源 ======
self.addEventListener('install', (event) => {
  event.waitUntil(
    caches.open(CACHE_NAME).then((cache) => {
      console.log('[SW] 预缓存静态资源');
      // Use addAll with error tolerance (some resources may not exist)
      return Promise.allSettled(
        STATIC_ASSETS.map((url) => cache.add(url))
      );
    }).then(() => self.skipWaiting())
  );
});

// ====== 激活：清理旧缓存 ======
self.addEventListener('activate', (event) => {
  event.waitUntil(
    caches.keys().then((keys) => {
      return Promise.all(
        keys.filter((key) => key !== CACHE_NAME).map((key) => caches.delete(key))
      );
    }).then(() => self.clients.claim())
  );
});

// ====== 请求拦截 ======
self.addEventListener('fetch', (event) => {
  const { request } = event;
  const url = new URL(request.url);

  // 跳过非 GET 请求
  if (request.method !== 'GET') return;

  // 跳过 Chrome 扩展和浏览器内部请求
  if (!url.protocol.startsWith('http')) return;

  // 跳过上传/下载/状态等动态 API 路由
  if (url.pathname.startsWith('/upload') ||
      url.pathname.startsWith('/status/') ||
      url.pathname.startsWith('/download/') ||
      url.pathname.startsWith('/cleanup/') ||
      url.pathname.startsWith('/error/') ||
      url.pathname.startsWith('/result/')) {
    return;
  }

  // 静态资源：Cache-First
  if (
    url.pathname.startsWith('/static/') ||
    url.pathname === '/manifest.json' ||
    url.pathname === '/sw.js'
  ) {
    event.respondWith(cacheFirst(request));
    return;
  }

  // HTML 页面：Network-First（确保数据实时，离线时回退）
  if (request.mode === 'navigate' || request.headers.get('accept')?.includes('text/html')) {
    event.respondWith(networkFirst(request));
    return;
  }
});

/**
 * Cache-First 策略：先查缓存，缓存未命中再请求网络
 */
async function cacheFirst(request) {
  const cached = await caches.match(request);
  if (cached) return cached;

  try {
    const response = await fetch(request);
    if (response.ok) {
      const cache = await caches.open(CACHE_NAME);
      cache.put(request, response.clone());
    }
    return response;
  } catch (err) {
    return new Response('', { status: 408 });
  }
}

/**
 * Network-First 策略：先请求网络，失败时回退到缓存或离线页
 */
async function networkFirst(request) {
  try {
    const response = await fetch(request);
    if (response.ok && response.type === 'basic') {
      const cache = await caches.open(CACHE_NAME);
      cache.put(request, response.clone());
    }
    return response;
  } catch (err) {
    const cached = await caches.match(request);
    if (cached) return cached;

    // 离线且无缓存：返回离线页面
    const offlineCache = await caches.match('/offline');
    if (offlineCache) return offlineCache;

    throw err;
  }
}

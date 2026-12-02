const CACHE_NAME = 'presensi-static-v7';
const APP_ASSETS = [
	'/pwa/manifest-v5.json',
	'/pwa/icon/v5/64.png',
	'/pwa/icon/v5/180.png',
	'/pwa/icon/v5/192.png',
	'/pwa/icon/v5/512.png',
	'/static/app/images/logo-madrasah.png?v=4',
];

self.addEventListener('install', event => {
	event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(APP_ASSETS)));
	self.skipWaiting();
});

self.addEventListener('activate', event => {
	event.waitUntil(Promise.all([
		self.clients.claim(),
		caches.keys().then(keys => Promise.all(keys.filter(key => key.startsWith('presensi-static-') && key !== CACHE_NAME).map(key => caches.delete(key)))),
	]));
});

self.addEventListener('fetch', event => {
	const requestUrl = new URL(event.request.url);
	if (event.request.method !== 'GET' || requestUrl.origin !== self.location.origin) return;
	if (!requestUrl.pathname.startsWith('/static/') && !requestUrl.pathname.startsWith('/pwa/')) return;
	event.respondWith(caches.match(event.request).then(cached => cached || fetch(event.request)));
});

function base64UrlToUint8Array(value) {
	const padding = '='.repeat((4 - value.length % 4) % 4);
	const base64 = (value + padding).replace(/-/g, '+').replace(/_/g, '/');
	const raw = atob(base64);
	return Uint8Array.from([...raw].map(character => character.charCodeAt(0)));
}

self.addEventListener('push', event => {
	let data = {};
	try { data = event.data ? event.data.json() : {}; } catch (_) {}
	const title = data.title || 'Presensi Guru';
	const body = data.body || 'Ada pembaruan baru.';
	const options = {
		body,
		icon: '/pwa/icon/v5/192.png',
		badge: '/pwa/icon/v5/64.png',
		data: { url: data.url || '/guru/scan' },
		tag: data.tag || 'presensi-notification',
		renotify: true,
	};
	event.waitUntil(Promise.all([
		self.registration.showNotification(title, options),
		self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(clients => {
			clients.forEach(client => client.postMessage({
				type: 'push-notification',
				title,
				body,
				url: options.data.url,
			}));
		}),
	]));
});

self.addEventListener('notificationclick', event => {
	event.notification.close();
	const url = event.notification.data && event.notification.data.url ? event.notification.data.url : '/guru/scan';
	event.waitUntil(
		self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(clients => {
			const existing = clients.find(client => client.url && new URL(client.url).origin === self.location.origin);
			if (existing) {
				existing.focus();
				return existing.navigate(url);
			}
			return self.clients.openWindow(url);
		})
	);
});
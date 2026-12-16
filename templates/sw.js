self.addEventListener('install',event=>event.waitUntil(self.skipWaiting()))
self.addEventListener('activate',event=>event.waitUntil(self.clients.claim()))
self.addEventListener('fetch',event=>{
 if(event.request.mode!=='navigate'||event.request.method!=='GET')return
 event.respondWith(fetch(event.request).catch(()=>new Response('<!doctype html><html lang=ar dir=rtl><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>طلّة</title><body style="font:18px system-ui;text-align:center;padding:18vh 1rem;color:#522197;background:#f6f0ff"><h1>طلّة</h1><p>اتصال الإنترنت انقطع. اتأكد من الشبكة وجرب تاني.</p><button style="font:inherit" onclick="location.reload()">إعادة المحاولة</button></body></html>',{status:503,headers:{'Content-Type':'text/html;charset=UTF-8'}})))
})
self.addEventListener('notificationclick',e=>{e.notification.close();e.waitUntil(self.clients.openWindow('/panel/alerts/'))})

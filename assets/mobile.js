(()=>{
const $=s=>document.querySelector(s),owner=document.body.dataset.owner
const sw='serviceWorker' in navigator?navigator.serviceWorker.register('/sw.js').catch(()=>null):null
document.querySelectorAll('.phoneDock a').forEach(a=>{if(a.dataset.item===document.body.dataset.page)a.setAttribute('aria-current','page')})
const install=$('#installApp'),notify=$('#notifyApp'),note=$('#notifyNote')
if(install){
 window.addEventListener('beforeinstallprompt',e=>{
   e.preventDefault();install.hidden=false
   install.onclick=async()=>{await e.prompt();install.hidden=true}
 })
 if(/iPhone|iPad|iPod/.test(navigator.userAgent)&&!navigator.standalone){
  install.hidden=false;install.onclick=()=>alert('من قائمة المشاركة في Safari، اختار إضافة إلى الشاشة الرئيسية.')
 }
}
const key='talla:alerts:'+owner
if(owner&&sw&&'Notification' in window){
 const active=()=>Notification.permission==='granted'&&localStorage.getItem(key)==='yes'
 if(notify){
  const refresh=()=>{notify.textContent=active()?'إيقاف إشعارات المتصفح':'تفعيل إشعارات المتصفح';note.textContent=Notification.permission==='denied'?'اسمح بالإشعارات من إعدادات الموقع في المتصفح.':'الإشعارات بتوصلك طول ما لوحة التحكم مفتوحة على الجهاز ده.'}
  notify.hidden=false;refresh()
  notify.onclick=async()=>{
   if(active())localStorage.removeItem(key)
   else if(await Notification.requestPermission()==='granted'&&await sw)localStorage.setItem(key,'yes')
   refresh()
  }
 }
 window.addEventListener('talla-notice',async e=>{
  if(!active()||Number(localStorage.getItem(key+':last'))>=e.detail.id)return
  const reg=await sw
  if(reg&&reg.active){
   localStorage.setItem(key+':last',e.detail.id)
   reg.showNotification('طلّة',{body:'عندك إشعارات جديدة، افتح طلّة للتفاصيل',tag:key,icon:'/static/icon192.png',dir:'rtl'}).catch(()=>{})
  }
 })
}else if(note)note.textContent='المتصفح ده مش بيدعم الإشعارات هنا. على آيفون جرّب فتح طلّة من الشاشة الرئيسية.'
for(const input of document.querySelectorAll('form input[type=file][name=video]')){
 const form=input.form,button=form.querySelector('button'),box=document.createElement('div')
 box.className='fileMeter'
 form.append(box)
 let busy=false,token
 input.addEventListener('change',()=>{token=null;box.replaceChildren()})
 form.addEventListener('submit',e=>{
  if(e.defaultPrevented)return
  e.preventDefault()
  if(busy)return
  const payload=new FormData(form)
  if(button.name)payload.set(button.name,button.value)
  const meter=document.createElement('progress'),label=document.createElement('span'),retry=document.createElement('button')
  meter.max=100;meter.value=0;label.role='status';label.textContent='جاري رفع الفيديو…'
  retry.type='button';retry.textContent='إعادة المحاولة';retry.onclick=()=>form.requestSubmit(button)
  box.replaceChildren(meter,label)
  const req=new XMLHttpRequest()
  req.open('POST',form.action);req.setRequestHeader('X-Talla-Upload','1')
  token ||= crypto.randomUUID?.() || Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-')
  req.setRequestHeader('X-Upload-Key',token)
  busy=true;button.disabled=input.disabled=true
  req.upload.onprogress=ev=>{
   if(!ev.lengthComputable)return
   meter.value=Math.floor(100*ev.loaded/ev.total)
   label.textContent=meter.value===100?'اكتمل النقل، بنراجع الفيديو…':'جاري الرفع '+meter.value+'٪'
  }
  function fail(reason){busy=false;button.disabled=input.disabled=false;label.textContent=reason;box.append(retry)}
  req.onerror=req.ontimeout=()=>fail('الاتصال انقطع. اتأكدي من اتصالك قبل إعادة الرفع.')
  req.onload=()=>{
   if(req.status===200&&req.getResponseHeader('X-Talla-Saved')==='1'){location.replace('/panel/profile/?uploaded='+Date.now()+'#portfolio');return}
   fail(req.status===413?'حجم الرفع أكبر من المسموح. جرّبي ملف أصغر.':req.status===400?req.responseText.slice(0,240):'تعذّر تأكيد الرفع. راجعي نماذج شغلك قبل إعادة المحاولة.')
  }
  queueMicrotask(()=>{if(form.elements.creator_guide)payload.set('creator_guide','1');req.send(payload)})
 })
}
})()

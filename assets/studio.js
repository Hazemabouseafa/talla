(() => {
  const {owner,page,cleared}=document.body.dataset;
  const notices=document.getElementById('liveNotices');
  if(!owner||!notices) return;
  let after=Number(notices.dataset.latest)||0;
  let polling=false;
  async function update(){
    if(polling||(document.hidden&&localStorage.getItem('talla:alerts:'+owner)!=='yes'))return;
    polling=true;
    try{
      const response=await fetch('/panel/live/notices/?after='+after,{cache:'no-store'});
      if(!response.ok||response.redirected)return;
      const {notices:items}=await response.json();
      if(!items.length)return;
      after=items[0].id;
      window.dispatchEvent(new CustomEvent('talla-notice',{detail:items[0]}));
      document.querySelector('.bell')?.classList.add('unread');
      notices.querySelector('a').textContent=items[0].title+' · عرض الإشعارات ←';
      notices.hidden=false;
    }catch{}finally{polling=false}
  }
  notices.querySelector('button').onclick=()=>notices.hidden=true;
  setInterval(update,10000);
  document.addEventListener('visibilitychange',update);

  for(const video of document.querySelectorAll('video[data-play]')){
    video.addEventListener('playing',async()=>{
      if(video.dataset.counted)return;
      video.dataset.counted='1';
      try{
        const response=await fetch('/panel/play/'+video.dataset.play+'/',{method:'POST',body:new FormData(document.querySelector('#playAuth'))});
        if(!response.ok)delete video.dataset.counted;
      }catch{delete video.dataset.counted}
    });
  }
  const prefix='talla:draft:2:'+owner+':';
  const expiry=7*86400000;
  try{
    if(cleared)localStorage.removeItem(prefix+cleared);
    for(const key of Object.keys(localStorage).filter(k=>k.startsWith('talla:draft:2:'))){
      try{if(!(JSON.parse(localStorage.getItem(key)).date>Date.now()-expiry))localStorage.removeItem(key)}
      catch{localStorage.removeItem(key)}
    }
    if(!['new','edit','invite','profile'].includes(page))return;
    const form=document.querySelector('form#editProfile,form.panel.form[enctype]');
    if(!form)return;
    const key=prefix+location.pathname;
    const elements=Array.from(form.elements).filter(e=>e.name && !['hidden','file','submit','button','password'].includes(e.type) && !e.name.startsWith('phone'));
    const panel=document.createElement('div');
    panel.className='draftInfo';
    panel.hidden=true;
    panel.innerHTML='<span role="status"></span><button type="button" class="text">مسح المسودة</button>';
    form.prepend(panel);
    function indicate(message){panel.hidden=false;panel.querySelector('span').textContent=message}
    const saved=JSON.parse(localStorage.getItem(key)||'null');
    const original=elements.map(e=>e.value);
    if(saved && !form.querySelector('.errorlist')){
      for(const el of elements){
        if(typeof saved.values[el.name]!=='string')continue;
        if(el.tagName==='SELECT' && ![...el.options].some(opt=>opt.value===saved.values[el.name]))continue;
        el.value=saved.values[el.name];
        if(el.tagName==='SELECT')el.dispatchEvent(new Event('change'));
      }
      indicate('استرجعنا مسودة النصوص من الجهاز ده. راجع البيانات قبل الحفظ.');
    }
    panel.querySelector('button').onclick=()=>{
      if(!confirm('مسح المسودة والرجوع للبيانات المحفوظة؟'))return;
      localStorage.removeItem(key);
      elements.forEach((el,index)=>{el.value=original[index];if(el.tagName==='SELECT')el.dispatchEvent(new Event('change'))});
      panel.hidden=true;
    };
    function save(e){
      if(!elements.includes(e.target))return;
      try{
        localStorage.setItem(key,JSON.stringify({date:Date.now(),values:Object.fromEntries(elements.map(el=>[el.name,el.value]))}));
        indicate('مسودة محفوظة على الجهاز ده فقط، من غير الصور والملفات.');
      }catch{indicate('الحفظ التلقائي متعذّر على الجهاز ده. احفظ التغييرات قبل الخروج.')}
    }
    form.addEventListener('input',save);
    form.addEventListener('change',save);
  }catch{}
})();

document.querySelectorAll('input[name=video][data-max]').forEach(field=>{
  field.addEventListener('change',()=>{
    const tooBig=Array.from(field.files).some(file=>file.size>Number(field.dataset.max));
    const slots=Number(field.dataset.slots || 1);
    field.setCustomValidity(field.files.length>slots ? 'عدد الفيديوهات المتاحة للإضافة: '+slots : tooBig?'اختاري فيديو حجمه ٢٠٠ ميجا أو أقل.':'');
    if(!field.validity.valid)field.reportValidity();
  });
});

(() => {
  const form=document.querySelector('#activateCreators');
  if(!form)return;
  const all=form.querySelector('#allCreators'), items=[...form.querySelectorAll('[name=creator_selection]')], button=form.querySelector('#reviewActivation');
  const action=form.elements.bulk_action, mode=form.elements.mode;
  function refresh(){
    const n=items.filter(e=>e.checked).length;
    all.checked=n>0 && n===items.length;
    all.indeterminate=n>0 && n<items.length;
    button.disabled=!n || !action.value;
    button.querySelector('span').textContent=n;
    form.querySelector('#bulkCompose').hidden=!['notice','wa'].includes(action.value);
    form.querySelectorAll('[data-for]').forEach(el=>el.hidden=el.dataset.for!==action.value);
    form.querySelector('#bulkTemplate').hidden=mode.value!=='template';
    form.querySelector('#featureHint').hidden=action.value!=='feature';
    form.elements.title.required=action.value==='notice';
    form.elements.template.required=action.value==='wa' && mode.value==='template';
    form.elements.body.required=action.value==='notice'||(action.value==='wa' && mode.value==='text');
  }
  all.onchange=()=>items.forEach(el=>el.checked=all.checked);
  form.addEventListener('change',refresh);
  form.addEventListener('formdata',e=>{if(all.checked)e.formData.delete('creator_selection')});
  window.addEventListener('pageshow',refresh);
  refresh();
})();

;(() => {
  const photos = document.querySelectorAll('.enlargeCreator')
  if (!photos.length || typeof HTMLDialogElement === 'undefined') return
  const zoom = document.createElement('dialog')
  zoom.className = 'creatorZoom'
  zoom.setAttribute('aria-label','صورة صانعة المحتوى بالحجم الكامل')
  const close = document.createElement('button')
  close.type = 'button'
  close.textContent = 'إغلاق ×'
  const image = document.createElement('img')
  zoom.append(close, image)
  document.body.append(zoom)
  close.onclick = () => zoom.close()
  zoom.onclick = e => { if (e.target === zoom) zoom.close() }
  zoom.onclose = () => image.removeAttribute('src')
  photos.forEach(button => button.onclick = () => {
    const photo = button.parentElement.querySelector('.creatorImage')
    image.src = photo.src
    image.alt = photo.alt
    zoom.showModal()
  })
})()

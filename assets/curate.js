(() => {
 const copy=document.querySelector('#copySettings'), form=document.querySelector('#curateForm')
 const tabs=[...document.querySelectorAll('[data-tab]')]
 function select(key){
   if(!tabs.some(t=>t.dataset.tab===key))key='main'
   tabs.forEach(t=>t.setAttribute('aria-pressed',String(t.dataset.tab===key)))
   copy.hidden=key==='media'
   document.querySelectorAll('[data-section]').forEach(p=>p.hidden=p.dataset.section!==key)
 }
 tabs.forEach(t=>t.onclick=()=>{select(t.dataset.tab);history.replaceState(null,'','#'+t.dataset.tab)})
 copy.addEventListener('invalid',e=>select(e.target.closest('[data-section]').dataset.section),true)
 select(copy.querySelector('.errorlist')?.closest('[data-section]')?.dataset.section||location.hash.slice(1))
 const ranks=[...copy.querySelectorAll('[name^=position_]')]
 ranks.forEach(el=>{
   el.dataset.prev=el.value
   el.onchange=()=>{
     if(!el.checkValidity())return
     const other=ranks.find(f=>f!==el && f.value===el.value)
     if(other)other.value=other.dataset.prev=el.dataset.prev
     el.dataset.prev=el.value
   }
 })
 const library=JSON.parse(document.querySelector('#clipLibrary').textContent),search=document.querySelector('#searchLibrary')
 const dialog=document.querySelector('#clipDialog'),video=dialog.querySelector('video')
 dialog.querySelector('button').onclick=()=>dialog.close()
 dialog.onclose=()=>{video.removeAttribute('src');video.load()}
 const slots=[...form.querySelectorAll('[data-slot]')]
 function populate(el,initial){
   const row=el.closest('.clipSlot'),button=row.querySelector('button')
   const value=initial?library.find(c=>c[el.dataset.slot]===Number(el.dataset.rank))?.key:el.value
   const q=search.value.trim().toLowerCase()
   const list=library.filter(c=>c.key===value||c.title.toLowerCase().includes(q))
   el.replaceChildren(new Option('بدون فيديو',''),...list.map(c=>new Option(c.title,c.key)))
   el.value=value||''
   el.onchange=()=>{
     const clip=library.find(c=>c.key===el.value)
     row.querySelector('small').textContent=clip?.state||''
     button.disabled=!clip
     button.onclick=()=>{video.src='/files/clip/'+clip.id+'/';dialog.showModal()}
   }
   el.onchange()
 }
 slots.forEach(s=>populate(s,true))
 search.oninput=()=>slots.forEach(s=>populate(s,false))
 search.onkeydown=e=>{if(e.key==='Enter')e.preventDefault()}
 form.elements.curate.disabled=false
})()

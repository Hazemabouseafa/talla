
const paths=['M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z','M21 21l-5-5 M18 10a8 8 0 1 1-16 0 8 8 0 1 1 16 0','M3 10v5l17 5V4L3 10z M7 16l2 5h4l-2-4','M2 11L22 2l-8 20-3-9z M11 13L22 2','M5 4h14v18H5z M9 2h6v4H9z M9 11h6 M9 16h4','M4 12l5 5L21 5','M3 21v-2a9 6 0 0 1 18 0v2 M16 6a4 4 0 1 1-8 0 4 4 0 1 1 8 0','M2 5h20v14H2z M2 10h20 M6 15h4','M5 10a7 7 0 0 1 14 0v5l2 3H3l2-3z M10 21h4','M3 7h17l-4-4 M21 17H4l4 4','M12 4v16 M4 12h16','M15 6l-6 6 6 6','M3 6h18M3 12h18M3 18h18','M3 11L12 3l9 8v10h-6v-7H9v7H3z'];
const icon=i=>'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="'+paths[i]+'"/></svg>';document.querySelectorAll("[data-icon]").forEach(e=>e.innerHTML=icon(+e.dataset.icon));function toggleNav(){document.querySelector('aside').classList.toggle('open')}
document.addEventListener('click',e=>{const btn=e.target.closest('[data-go]');if(btn){e.preventDefault();location.assign('/panel/'+btn.dataset.go)}})

const transfer=document.getElementById('transfer')
if(transfer && transfer.elements.receipt){
 const due=document.getElementById('due'),file=transfer.elements.receipt,preview=document.getElementById('preview')
 const sync=()=>due.textContent=transfer.querySelector('[name=package]:checked').dataset.price
 transfer.addEventListener('change',sync);sync()
 file.addEventListener('change',()=>{
   if(preview.src)URL.revokeObjectURL(preview.src)
   const f=file.files[0];preview.hidden=true;file.setCustomValidity('')
   if(!f)return
   if(f.size>5242880||!['image/png','image/jpeg'].includes(f.type)){file.setCustomValidity('اختار صورة PNG أو JPEG حتى ٥ ميجا');file.reportValidity();return}
   preview.src=URL.createObjectURL(f);preview.hidden=false
 })
}
document.addEventListener('keydown',e=>{if(e.key==='Escape')document.querySelector('aside.open')?.classList.remove('open')})
document.addEventListener('click',e=>{if(!e.target.closest('aside,.mobile'))document.querySelector('aside.open')?.classList.remove('open')})
const notice=document.getElementById('paymentUpdate')
if(notice){
  const checkPayments=async()=>{
    if(document.hidden)return
    try{
      const resp=await fetch('/panel/payments/updates/',{cache:'no-store'})
      if(!resp.ok||resp.redirected)return
      const {count,last}=await resp.json()
      notice.hidden=(Number(notice.dataset.last)===(last||0)&&Number(notice.dataset.count)===count)
      notice.querySelector('span').textContent='طلبات الدفع قيد المراجعة • '+count
    }catch{}
  }
  setInterval(checkPayments,30000)
  document.addEventListener('visibilitychange',checkPayments)
  window.addEventListener('focus',checkPayments)
}

;(() => {
  const box=document.querySelector('#chat .messagesList')
  if(!box)return
  box.scrollTop=box.scrollHeight
  const url=new URL(location.href)
  url.searchParams.set('thread','1')
  async function refresh(){
    try {
      if(document.hidden)return
      const response=await fetch(url,{cache:'no-store'})
      if(!response.ok || response.redirected)return
      const doc=new DOMParser().parseFromString(await response.text(),'text/html')
      const fresh=doc.querySelector('.messagesList')
      if(fresh && fresh.innerHTML!==box.innerHTML){
        const follow=box.scrollHeight-box.scrollTop-box.clientHeight<50
        box.replaceChildren(...fresh.childNodes)
        if(follow)box.scrollTop=box.scrollHeight
      }
    }catch{}finally{setTimeout(refresh,8000)}
  }
  setTimeout(refresh,8000)
})()

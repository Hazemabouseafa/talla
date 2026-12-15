(()=>{
const all=s=>[...document.querySelectorAll(s)], by=id=>document.getElementById(id)
const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches
const videos=all('video[data-src]')
const watch=new IntersectionObserver(entries=>entries.forEach(({target:v,isIntersecting})=>{
 v.visible=isIntersecting
 if(!isIntersecting){v.pause();return}
 if(v.dataset.poster){v.poster=v.dataset.poster;if(!v.src)v.src=v.dataset.src}
 v.resume()
}),{threshold:.12})
videos.forEach(v=>{
 const sound=v.parentNode.querySelector('.sound')
 function play(){if(!v.src)v.src=v.dataset.src;v.play().catch(()=>{})}
 v.resume=()=>{if(v.visible&&!document.hidden&&v.hasAttribute('data-auto')&&!reduced&&!navigator.connection?.saveData&&!v.stopped&&v.muted)play()}
 v.onplay=()=>videos.forEach(other=>{if(other!==v && (!v.muted||v.controls)){other.muted=true;other.pause()}})
 if(sound){
  const icon=()=>{sound.textContent=v.paused?'▶':v.muted?'🔇':'🔊';sound.setAttribute('aria-label',v.paused?'تشغيل بالصوت':v.muted?'تشغيل الصوت':'كتم الصوت')}
  v.onvolumechange=v.onplaying=v.onpause=icon
  sound.onclick=()=>{if(v.paused){v.stopped=false;v.muted=false;play()}else{v.muted=!v.muted;if(!v.muted)v.onplay()}}
  v.onkeydown=e=>{if(['Enter',' '].includes(e.key)){e.preventDefault();v.click()}}
  v.onclick=()=>{v.stopped=!v.paused;if(v.paused)play();else v.pause()}
 }
 watch.observe(v)
})
document.addEventListener('visibilitychange',()=>videos.forEach(v=>document.hidden?v.pause():v.resume()))
all('[data-topic]').forEach(b=>b.onclick=()=>{
 const form=by('signin')
 if(!form){if(document.querySelector('.heroCopy a[href="/panel/people/"]'))location.href='/panel/people/?category='+b.dataset.topic;else document.querySelector('.heroCopy .actions')?.scrollIntoView();return}
 const input=document.createElement('input')
 input.type='hidden';input.name='discover_category';input.value=b.dataset.topic
 form.append(input);form.requestSubmit(form.querySelector('[value=brand]'));input.remove()
})
const tabs=all('#how .tabs button')
tabs.forEach((b,i)=>b.onclick=()=>tabs.forEach((t,j)=>{
 t.classList.toggle('active',i===j);t.setAttribute('aria-pressed',i===j);all('.stepSet')[j].hidden=i!==j
}))
all('[data-slide]').forEach(b=>{
 const rail=b.closest('section').querySelector('.scrollRail')
 b.onclick=()=>rail.scrollBy({left:-b.dataset.slide*(rail.firstElementChild.offsetWidth+18),behavior:reduced?'instant':'smooth'})
})
const up=by('goUp'),signup=by('mobileSignup')
up.onclick=()=>window.scrollTo({top:0,behavior:reduced?'instant':'smooth'})
function update(){up.hidden=scrollY<550;if(signup)signup.hidden=scrollY<520||document.querySelector('footer').getBoundingClientRect().top<innerHeight+70}
addEventListener('scroll',update,{passive:true});update()
if(!reduced){
 const reveal=new IntersectionObserver(entries=>entries.forEach(({target:e,isIntersecting})=>{
 if(!isIntersecting)return
 reveal.unobserve(e)
 if(e.dataset.tally){const start=performance.now();requestAnimationFrame(function tick(now){const t=Math.min(1,Math.max(0,(now-start)/600));e.textContent=Math.round(e.dataset.tally*(1-(1-t)**3));if(t<1)requestAnimationFrame(tick)})}
 else e.animate([{opacity:.55,transform:'translateY(12px)'},{opacity:1,transform:'translateY(0)'}],{duration:360,easing:'ease-out'})
 }))
 all('[data-tally],body>section').forEach(e=>reveal.observe(e))
}
})()

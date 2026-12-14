(() => {
  const normalize = value => value.toLowerCase().normalize('NFKD')
    .replace(/[\u064b-\u065f\u0300-\u036f\u200f\u0640]/g,'')
    .replace(/[٠-٩۰-۹]/g,d=>d.charCodeAt(0)&15).replace(/ة/g,'ه').replace(/ى/g,'ي')
    .replace(/[\s()+.-]/g,'');
  const names = lang => window.Intl?.DisplayNames ? new Intl.DisplayNames([lang],{type:'region'}) : null;
  const english=names('en'), arabic=names('ar');
  const alias={AE:'UAE دبي',SA:'KSA سعودية',US:'USA امريكا',GB:'UK انجلترا بريطانيا',EG:'مصر Egypt'};
  for(const select of document.querySelectorAll('.phonePair select,select[data-governorates]')){
    if (!window.HTMLDialogElement || !HTMLDialogElement.prototype.showModal) continue;
    const cities=select.dataset.governorates && JSON.parse(select.dataset.governorates);
    const entries=Array.from(select.options,(opt,index)=>{
      if(cities) return {iso:opt.value, name:opt.text, code:'', index,
        terms:[opt.value,...String(cities[opt.value] || '').split('|')].filter(Boolean).map(normalize)};
      const [code,...words]=opt.text.split(' ');
      const name=words.join(' ').replace(/\u200f/g,'');
      const iso=opt.value;
      const terms=[name,iso,english?.of(iso),arabic?.of(iso),alias[iso]].filter(Boolean).map(normalize);
      return {code,name,iso,terms};
    });
    const trigger=document.createElement('button');
    trigger.type='button';
    trigger.className='dialTrigger';
    trigger.setAttribute('aria-haspopup','dialog');
    trigger.setAttribute('aria-expanded','false');
    trigger.innerHTML='<img alt=""><bdi dir=ltr></bdi><svg width="14" height="14" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 6l5 5 5-5" stroke="currentColor" stroke-width="2" fill="none"/></svg>';
    if(cities){
      trigger.className='cityTrigger';
      trigger.querySelector('img').remove();
      trigger.querySelector('bdi').dir='rtl';
      trigger.id=select.id+'_button';
      if(select.labels[0])select.labels[0].htmlFor=trigger.id;
    }
    const popup=document.createElement('dialog');
    popup.className='dialMenu';
    popup.dir='rtl';
    popup.id=select.id+'_menu';
    trigger.setAttribute('aria-controls',popup.id);
    popup.setAttribute('aria-label','اختيار مفتاح الدولة');
    popup.innerHTML='<div class="dialHead"><strong>اختار الدولة</strong><button type="button" aria-label="إغلاق">×</button></div><input type="search" autocomplete="off" dir="auto" role="combobox" aria-label="بحث باسم الدولة أو المفتاح" aria-expanded="true" aria-autocomplete="list" placeholder="بحث باسم الدولة أو المفتاح" autofocus><div class="dialResults" role="listbox" aria-label="الدول"></div><div role="status" class="dialEmpty" hidden>مفيش نتيجة. جرّب اسم تاني أو مفتاح الدولة.</div>';
    const input=popup.querySelector('input'), list=popup.querySelector('.dialResults');
    if(cities){
      popup.setAttribute('aria-label','اختيار المحافظة');
      popup.querySelector('strong').textContent='اختاري المحافظة';
      input.placeholder='ابحثي باسم المحافظة';
      input.setAttribute('aria-label',input.placeholder);
      list.setAttribute('aria-label','محافظات مصر');
      popup.querySelector('.dialEmpty').textContent='مفيش محافظة بالاسم ده. جرّبي كتابة جزء من الاسم.';
    }
    list.id=popup.id+'_choices';
    input.setAttribute('aria-controls',list.id);
    let results=[], active=0;
    const flag=iso=>'/static/vendor/flags/'+iso+'.svg';
    function sync(){
      const item=entries[select.selectedIndex] || entries[0];
      if(cities){
        trigger.querySelector('bdi').textContent=item.name;
        trigger.setAttribute('aria-label','المحافظة، '+item.name);
        trigger.title=item.name;
        return;
      }
      trigger.querySelector('img').src=flag(item.iso);
      trigger.querySelector('bdi').textContent=item.code;
      trigger.title=item.name+' '+item.code;
      trigger.setAttribute('aria-label','مفتاح الدولة، '+trigger.title);
    }
    function highlight(i){
      list.children[active]?.classList.remove('highlight');
      active=Math.max(0,Math.min(i,results.length-1));
      const row=list.children[active];
      if(!row){input.removeAttribute('aria-activedescendant');return}
      row.classList.add('highlight');
      input.setAttribute('aria-activedescendant',row.id);
      row.scrollIntoView({block:'nearest',behavior:'instant'});
    }
    function filter(){
      const query=normalize(input.value);
      results=entries.filter(e=>!query || (/^\d+$/.test(query)
        ? e.code.slice(1).startsWith(query.replace(/^00/,'')) : e.terms.some(t=>t.includes(query))));
      list.replaceChildren(...results.map(item=>{
        const row=document.createElement('div');
        row.id=list.id+'_'+(cities?item.index:item.iso);
        row.setAttribute('role','option');
        row.setAttribute('aria-selected',String(item.iso===select.value));
        row.innerHTML='<img alt="" loading="lazy"><span></span><bdi dir="ltr"></bdi>';
        if(cities)row.querySelector('img').remove();
        else row.querySelector('img').src=flag(item.iso);
        row.querySelector('span').textContent=item.name;
        row.querySelector('bdi').textContent=item.code;
        row.addEventListener('click',()=>choose(item));
        return row;
      }));
      popup.querySelector('.dialEmpty').hidden=results.length>0;
      list.scrollTop=0;
      highlight(0);
    }
    function choose(item){
      if(!item)return;
      select.value=item.iso;
      select.dispatchEvent(new Event('change',{bubbles:true}));
      popup.close();
      if(cities)trigger.focus();
      else select.closest(".phonePair").querySelector("input").focus();
    }
    function position(){
      const rect=trigger.getBoundingClientRect();
      const width=Math.min(350,innerWidth-24);
      popup.style.width=width+'px';
      popup.style.left=Math.max(12,Math.min(rect.left,innerWidth-width-12))+'px';
      popup.style.top=(innerWidth<600 ? Math.max(12,(innerHeight-popup.offsetHeight)/2)
        : Math.max(12,Math.min(rect.bottom+6,innerHeight-popup.offsetHeight-12)))+'px';
    }
    trigger.onclick=()=>{
      input.value='';
      popup.showModal();
      trigger.setAttribute('aria-expanded','true');
      filter();position();input.focus();
    };
    popup.onclose=()=>trigger.setAttribute('aria-expanded','false');
    popup.querySelector('button').onclick=()=>popup.close();
    popup.onclick=e=>{
      const r=popup.getBoundingClientRect();
      if(e.target===popup && (e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom))popup.close();
    };
    popup.addEventListener('keydown',e=>{
      e.stopPropagation();
      if(e.key==='Escape'){e.preventDefault();popup.close();return}
      if(e.target!==input || e.isComposing)return;
      if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();highlight(active+(e.key==='ArrowDown'?1:-1))}
      if(e.key==='Enter'){e.preventDefault();choose(results[active])}
    });
    popup.addEventListener('keyup',e=>e.stopPropagation());
    input.oninput=filter;
    window.addEventListener('resize',()=>{if(popup.open)position()});
    select.addEventListener('change',sync);
    select.form?.addEventListener('reset',()=>requestAnimationFrame(sync));
    window.addEventListener('pageshow',sync);
    sync();
    select.hidden=true;
    select.after(trigger);
    if(cities && location.hash==='#'+select.id)trigger.scrollIntoView({block:'center'});
    document.body.append(popup);
  }
})();

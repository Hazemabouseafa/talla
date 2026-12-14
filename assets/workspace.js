(() => {
  const menu = document.querySelector('.account');
  if (menu) {
    document.addEventListener('click', e => { if (!menu.contains(e.target)) menu.open = false; });
    document.addEventListener('keydown', e => {
      if (e.key === 'Escape' && menu.open) {
        menu.open = false;
        menu.querySelector('summary').focus();
      }
    });
    menu.addEventListener('focusout', e => {
      if (e.relatedTarget && !menu.contains(e.relatedTarget)) menu.open = false;
    });
  }
  const root = document.querySelector('[data-tour]')?.closest('[data-role]');
  if (!root || !window.driver?.js) return;
  const creator = root.dataset.role === 'creator';
  const editing = root.classList.contains('editProfile');
  const key = 'talla:guide:1:' + root.dataset.user + ':' + (editing ? 'profile' : 'home');
  const onboarding = creator && editing && root.dataset.onboarding;
  const steps = [];
  function step(element, title, description) {
    if (document.querySelector(element)) steps.push({element, popover: {title, description}});
  }
  if (editing) {
    step('#identity','الاسم ورقم واتساب','الرقم المصري ينفع يبدأ بـ 01. لو رقم دولي، اكتب كود الدولة. التواصل متاح بعد قبول التعاون بس.');
    step('#about',creator?'إيه اللي بيميّز شغلك؟':'عرّفنا بالبراند',creator?'اختاري صورة واضحة واكتبي سطرين عن نوع الفيديوهات اللي بتحبي تصوّريها.':'ارفع اللوجو واكتب نبذة قصيرة عن منتجاتك ونوع المحتوى اللي بتدور عليه.');
    if (creator) step('#work','خلّي الوصول ليكي أسهل','حددي محافظتك وتخصصك وخبرتك. تقدري تسيبي السعر فاضي لو بيتغير حسب المطلوب.');
    step('#saveProfile','احفظ التغييرات',creator?'احفظي بياناتك الأول، وبعدين ارفعي نموذج شغل من القسم اللي تحت.':'بعد الحفظ تقدر تختار صانعة محتوى من صفحة اكتشف المواهب.');
    if (creator) step('#portfolio label','أول فيديو ليكي','فيديو واحد من تصويرك كفاية كبداية. اختاري الملف واضغطي على رفع الفيديو.');
  } else {
    step('.start',creator?'ابدئي من بروفايلك':'جهّز حساب البراند',creator?'من هنا هتعرفي إيه اللي ناقص بروفايلك. كمّلي البيانات علشان البراند يعرف أسلوبك.':'أضف اللوجو ونبذة عن البراند علشان صانعات المحتوى يعرفوا مين بيدعوهم.');
    step('.start .secondary',creator?'اختاري حملة مناسبة':'اختار بنفسك',creator?'راجعي المطلوب والأجر وموعد التسليم قبل التقديم.':'تصفّح نماذج الشغل وابعت دعوة مباشرة لصانعة المحتوى المناسبة.');
    if (!creator) step('.inner [data-go="new/"]','أو انشر حملة','حدّد الميزانية والمطلوب واستقبل طلبات التقديم في مكان واحد.');
    step('.metrics','تابع الطلبات',creator?'اضغطي على الأرقام علشان تراجعي دعواتك وتقديماتك.':'اضغط على الإحصائيات لمراجعة الحملات والطلبات والتعاونات.');
    step('.account summary','قائمة حسابك','من هنا تقدر تعدّل الملف، تعيد الجولة أو تسجّل خروجك.');
  }
  const profile = document.querySelector('#editProfile');
  const upload = document.querySelector('#uploadSample');
  if (onboarding) {
    const [identity, about, work, save, video] = steps;
    identity.popover.title = 'أهلاً بيكي في طلّة';
    identity.popover.description = 'راجعِي اسمك ورقم واتساب. تقدري تعدّلي البيانات هنا قبل ما تضغطي التالي.';
    for (const current of [identity, about, work]) {
      current.popover.onNextClick = () => {
        const invalid = document.querySelector(current.element).querySelector(':invalid');
        if (invalid) return invalid.reportValidity();
        guide.moveNext();
      };
    }
    save.popover.title = 'احفظي بروفايلك';
    save.popover.description = 'هنحفظ اللي كتبتيه ونكمّل مع بعض عند أول فيديو.';
    save.popover.nextBtnText = 'حفظ ومتابعة';
    save.popover.onNextClick = () => profile.requestSubmit();
    video.element = '#uploadSample';
    video.popover.description = 'اختاري فيديو من تصويرك واضغطي رفع الفيديو. تقدري كمان ترفعيه بعدين من نماذج شغلي.';
    video.popover.nextBtnText = 'هرفعه بعدين';
    video.popover.onNextClick = () => {
      if (upload.elements.video.files.length) upload.requestSubmit(upload.querySelector('[name=upload]'));
      else guide.moveNext();
    };
    step('.profileHeading','بياناتك اتحفظت',root.querySelector('progress').value === root.querySelector('progress').max
      ? 'كمّلتي كل خطوات البروفايل. تقدري تتابعي حالة حسابك من لوحة التحكم.'
      : 'تقدري تكمّلي باقي الخطوات في أي وقت من الملف الشخصي.');
    steps.at(-1).popover.onNextClick = () => location.assign('/panel/');
    for (const form of [profile, upload]) {
      form.addEventListener('submit', () => {
        if (!guide.isActive()) return;
        const marker = document.createElement('input');
        marker.type='hidden';
        marker.name='creator_guide';
        marker.value='1';
        form.append(marker);
      });
    }
  }
  const guide = window.driver.js.driver({
    steps, animate: !matchMedia('(prefers-reduced-motion: reduce)').matches,
    showProgress:true, progressText:'{{current}} من {{total}}', nextBtnText:'التالي',
    prevBtnText:'السابق', doneBtnText:onboarding?'لوحة التحكم':'تمام', popoverClass:'tallaGuide',
    stageRadius:15, stagePadding:5, overlayOpacity:.48,
    onPopoverRender: pop => {
      if (onboarding && guide.getActiveIndex() === 4) {
        const updateLabel = () => pop.nextButton.textContent = upload.elements.video.files.length ? 'رفع ومتابعة' : 'هرفعه بعدين';
        upload.elements.video.onchange = updateLabel;
        updateLabel();
      }
      pop.closeButton.setAttribute('aria-label','تخطي الجولة');
      pop.closeButton.textContent='تخطي';
    }
  });
  function start(index = 0) {
    if (menu) menu.open=false;
    try {localStorage.setItem(key,'seen')} catch {}
    guide.drive(index);
  }
  root.querySelector('[data-tour]').addEventListener('click',()=>start());
  if (profile) {
    let dirty = false;
    profile.addEventListener('input',()=>dirty=true);
    profile.addEventListener('change',()=>dirty=true);
    profile.addEventListener('submit',()=>dirty=false);
    window.addEventListener('beforeunload', e => {
      if (dirty) {e.preventDefault(); e.returnValue='';}
    });
  }
  const url = new URL(location.href);
  const replay = url.searchParams.get('tour') === '1';
  if (replay) {
    url.searchParams.delete('tour');
    history.replaceState(null,'',url);
  }
  let first=false;
  try {first=!localStorage.getItem(key)} catch {}
  if (onboarding) {
    try {localStorage.setItem('talla:guide:1:' + root.dataset.user + ':home','seen')} catch {}
    const error = profile.querySelector('.errorlist')?.closest('fieldset');
    const correction = steps.findIndex(step => step.element === '#' + error?.id);
    start({start:0, video:4, finish:5, correct:Math.max(0,correction)}[onboarding]);
  } else if (replay || (first && !editing && root.querySelector('progress'))) start();
})();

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
  const guide = window.driver.js.driver({
    steps, animate: !matchMedia('(prefers-reduced-motion: reduce)').matches,
    showProgress:true, progressText:'{{current}} من {{total}}', nextBtnText:'التالي',
    prevBtnText:'السابق', doneBtnText:'تمام', popoverClass:'tallaGuide',
    stageRadius:15, stagePadding:5, overlayOpacity:.48,
    onPopoverRender: pop => {
      pop.closeButton.setAttribute('aria-label','تخطي الجولة');
      pop.closeButton.textContent='تخطي';
    }
  });
  function start() {
    if (menu) menu.open=false;
    try {localStorage.setItem(key,'seen')} catch {}
    guide.drive();
  }
  root.querySelector('[data-tour]').addEventListener('click',start);
  const profile = document.querySelector('#editProfile');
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
  if (replay || (first && !editing && root.querySelector('progress'))) start();
})();

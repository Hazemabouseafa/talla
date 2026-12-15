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
  const latest = document.querySelector('.acceptedShortcut[data-latest]');
  let showingAcceptance=false;
  if (latest && window.driver?.js && !location.search.includes('tour=1')) {
    const key = 'talla:accepted:' + latest.dataset.owner + ':' + latest.dataset.latest;
    let seen = true;
    try {seen = !!localStorage.getItem(key)} catch {}
    if (!seen) {
      try {localStorage.setItem(key,'seen')} catch {}
      window.driver.js.driver({
        steps:[{element:'.acceptedShortcut',popover:{title:'تم قبول التعاون',description:'افتح التعاونات المقبولة، واختار اسم الحملة علشان تلاقي زر واتساب. تقدر ترجع للقسم من قائمة الحساب فوق.'}}],
        disableActiveInteraction:true,doneBtnText:'تمام',popoverClass:'tallaGuide',
        animate:!matchMedia('(prefers-reduced-motion: reduce)').matches
      }).drive();
      showingAcceptance=true;
    }
  }
  const route = document.querySelector('[data-guide-page]')?.dataset.guidePage;
  if (route && window.driver?.js) {
    const tips = [];
    function tip(element, title, description) {
      if (document.querySelector(element)) tips.push({element, popover:{title, description}});
    }
    const follow = document.querySelector('[data-follow]');
    const creatorRoute = !follow && ['choose','campaigns','campaign','direct','applications','deal'].includes(route);
    const detail = document.querySelector('[data-source]');
    const accepted = route === 'accepted' && document.querySelector('[data-accepted]');
    if (accepted) {
      const creator=accepted.dataset.roleName === 'creator';
      if (accepted.dataset.accepted) {
        tip('.walkTools a','مكان التعاونات المقبولة','من هنا أو من قائمة حسابك فوق، تقدر ترجع لكل التعاونات المقبولة سواء بدأت بحملة أو بدعوة مباشرة.');
        tip('.contactPeer h3',creator?'راجعي اسم البراند':'راجع اسم صانعة المحتوى',creator?
          'اتأكدي من اسم البراند والأجر النهائي وميعاد التسليم قبل التواصل.':'اتأكد إنك فاتح طلب صانعة المحتوى اللي اخترتها وراجع الأجر النهائي وميعاد التسليم.');
        tip('.contactPeer a',creator?'تواصلي مع البراند':'تواصل مع صانعة المحتوى',creator?
          'بعد الجولة اضغطي هنا لفتح واتساب. عرّفي نفسك واذكري اسم الحملة، وبعدها ابعتي الرسالة بنفسك.':
          'بعد الجولة اضغط هنا لفتح واتساب. ابدأ باسم البراند والحملة واتفقوا على التسليم. مفيش رسالة بتتبعت تلقائيًا.');
        tip('#completion','بعد التسليم','بعد انتهاء الشغل وتسوية الأجر، أكّدوا انتهاء التعاون. لما الطرفين يأكدوا، كل طرف يقدر يقيّم التاني مرة واحدة.');
        tip('.noContact','التواصل غير متاح','تقدر ترجع للطلب من التعاونات لاحقًا أو تستخدم إبلاغ الإدارة.');
      } else {
        tip('form.tools','كل التعاونات المقبولة','هنا هتلاقي الحملات والدعوات اللي اتقبلت. ابحث باسم الحملة أو الطرف التاني.');
        tip('.item[data-response="3"]',creator?'افتحي التعاون':'افتح التعاون',creator?
          'اضغطي على اسم الحملة علشان تشوفي تفاصيل الاتفاق وتفتحي واتساب البراند.':
          'اضغط على اسم صانعة المحتوى علشان تراجع الاتفاق وتفتح واتساب من التفاصيل.');
        tip('.noRequests','مفيش تعاون مطابق','لو بتبحث امسح الفلاتر. أول ما يتم قبول طلب أو دعوة هتلاقي التعاون هنا.');
      }
    } else if (follow && route === 'campaigns') {
      tip('form.tools','دور على حملتك','ابحث باسم الحملة أو اختار التخصص وراجع حالة النشر على بطاقة الحملة.');
      tip('.tiles article button.outline','شوف المتقدمات','افتح تفاصيل الحملة علشان تشوف المتقدمات للحملة دي بس. إدارة الحملة مخصّصة لتعديل بياناتها.');
      tip('.tiles > p','مفيش نتائج','جرّب مسح الفلاتر أو ابدأ حملة جديدة.');
    } else if (follow && route === 'campaign') {
      tip('.campaignStatus','تابع حالة النشر',detail.dataset.state === 'pending'
        ? 'الحملة في انتظار مراجعة الإدارة. بعد النشر تقدر ترجع لها من حملاتي ثم تفاصيل الحملة.'
        : 'من «حملاتي» افتح تفاصيل أي حملة علشان تراجع حالتها والمتقدمات ليها.');
      tip('#applicants','هنا المتقدمات لحملتك','افتح طلب كل صانعة محتوى من اسمها. ومن «طلبات التقديم» تقدر تراجع كل حملاتك مع بعض.');
      tip('.item[data-response]','راجع كل طلب','افتح البروفايل وقارن نماذج الشغل، وبعدها اختار قائمة مختصرة أو قبول أو رفض.');
      tip('.noRequests','لسه مفيش متقدمات','لما توصلك طلبات هتظهر هنا بأسماء صانعات المحتوى وحالة كل طلب.');
    } else if (follow && route === 'applications') {
      tip('form.tools','رتّب طلبات التقديم','ابحث باسم الحملة أو صانعة المحتوى. اختار «قائمة مختصرة» واضغط بحث علشان تقارن المرشحات اللي اخترتهم.');
      tip('.item[data-response]','افتح طلب التقديم','اضغط على الاسم لمراجعة البروفايل والرد على الطلب. الحالة جنب الاسم بتوضح آخر قرار.');
      tip('.noRequests','مفيش طلبات مطابقة','امسح الفلاتر أو ارجع بعد وصول تقديمات جديدة.');
    } else if (follow && route === 'direct') {
      tip('form.tools','تابع الدعوات المرسلة','ابحث عن الدعوة بالاسم. علشان تشوف طلبات تغيير الأجر اختار «تعديل مقترح» واضغط بحث.');
      tip('.item[data-response]','افتح تفاصيل الدعوة','اضغط على اسم صانعة المحتوى علشان تراجع ردها. «في الانتظار» معناها إنك لسه مستني الرد.');
      tip('.item[data-response="6"] .tag','عندك عرض جديد','افتح الدعوة وقارن المبلغين قبل ما توافق على الأجر الجديد أو تنهي الدعوة.');
      tip('.noRequests','مفيش دعوات مطابقة','امسح الفلاتر أو ابعت دعوة من بروفايل صانعة المحتوى.');
    } else if (follow && route === 'deal') {
      const direct = detail.dataset.source === 'direct';
      const counter = direct && detail.dataset.status === '6';
      tip('.applicantLink',direct?'راجع صاحبة الدعوة':'قارن نماذج الشغل','افتح البروفايل في تبويب جديد وراجع الفيديوهات والتخصص والخبرة. ارجع هنا علشان تسجّل قرارك.');
      tip('.dealActions [value="1"]','ابدأ المراجعة','اختار مراجعة لتسجيل إنك بتراجع الطلب من غير قبول نهائي.');
      tip('.dealActions [value="2"]','اعمل قائمة مختصرة','ضيف المرشحة للقائمة، وارجع من طلبات التقديم وفلتر بالقائمة المختصرة قبل اختيار الأنسب.');
      if (counter) tip('.payChange','راجع تعديل الأجر','قارن أجر الفيديو الأصلي بالمبلغ المقترح واقرأ ملاحظات صانعة المحتوى.');
      tip('.dealActions [value="3"]',counter?'وافق على الأجر الجديد':'اقبل المتقدّمة',counter?'القبول بيعتمد المبلغ المقترح وبعدها افتح واتساب من رصيد التواصل.':'القبول بيحجز مكان في الحملة وبيتيح للبراند فتح واتساب برصيد التواصل.');
      tip('.dealActions [value="4"]',counter?'رفض وإنهاء الدعوة':'رفض الطلب',counter?'الرفض بينهي الدعوة بالكامل. لو محتاج تفكّر، سيبها من غير رد دلوقتي.':'الرفض بينهي الطلب. لو لسه بتقارن بين المتقدمات، سيب الطلب مفتوح.');
      tip('.dealActions [value="5"]','في انتظار الرد','لو احتجت تسحب الدعوة قبل الرد استخدم إلغاء. لو طلبت تعديل هتلاقي الأجر المقترح هنا.');

      if (['4','5'].includes(detail.dataset.status)) tip('.panel.form .tag','انتهى الطلب','الحالة موضحة هنا ومفيش رد تاني مطلوب.');
    } else if (route === 'choose') {
      tip('#findCampaign','إنتِ اللي بتقدّمي','اختاري حملة مناسبة وقدّمي عليها. هتلاقي رد البراند في «تقديماتي».');
      tip('#findInvite','أو البراند بيختارك','الدعوات بتوصلك في «الدعوات الواردة». افتحي كل دعوة علشان تقبلي أو ترفضي أو تقترحي أجر مختلف.');
    } else if (route === 'campaigns') {
      tip('form.tools','دوري على حملة','اكتبي اسم الحملة أو البراند، أو اختاري التخصص واضغطي بحث.');
      tip('.tiles article button','افتحي تفاصيل الحملة','قارني الأجر ونوع المحتوى وبعدين افتحي التفاصيل علشان تراجعي المطلوب قبل التقديم.');
      tip('.tiles > p','مفيش حملات مطابقة','جرّبي مسح الفلاتر أو ارجعي بعدين. لما حملة تظهر افتحي تفاصيلها من هنا.');
    } else if (route === 'campaign') {
      tip('.panel .description','راجعي المطلوب','اتأكدي إن نوع الفيديو والأجر وآخر يوم للتقديم وميعاد التسليم مناسبين ليكي.');
      tip('.panel.form form button.solid','قدّمي على الحملة','بعد الجولة اضغطي «قدّمي على الحملة» لو موافقة. هتتابعي الطلب من «تقديماتي» ورقم واتساب بيتشارك بعد الاتفاق وفتح التواصل.');
      tip('.panel.form .applyNotice','التقديم مش متاح دلوقتي','راجعي الرسالة هنا. لو حسابك تحت المراجعة، استني الاعتماد وبعدها اتأكدي إن التقديم لسه مفتوح.');
      tip('.panel.form [data-go^="deal/"]','قدّمتي بالفعل','اضغطي على حالة الطلب علشان تشوفي التفاصيل من غير ما تقدّمي تاني.');
    } else if (route === 'direct' || route === 'applications') {
      const invites = route === 'direct';
      tip('form.tools',invites?'الدعوات الواردة':'تابعي تقديماتك','ابحثي باسم البراند أو الحملة، أو اختاري حالة الطلب واضغطي بحث.');
      tip('.panel.form .item',invites?'افتحي الدعوة':'افتحي طلبك',invites?
        'هنا اسم البراند وحالة الدعوة. اضغطي على العنوان لعرض التفاصيل وخيارات الرد.':'اضغطي على اسم الحملة علشان تراجعي الحالة وتشوفي لو البراند وافق.');
      tip('.panel.form > p',invites?'مفيش دعوات مطابقة':'مفيش تقديمات مطابقة',invites?
        'أول ما توصلك دعوة افتحيها من هنا. تقدري تقبلي، ترفضي، أو تطلبي تعديل الأجر.':'بعد ما تقدّمي على حملة هتلاقي طلبك هنا. لو محدّدة فلاتر جرّبي تمسحيها.');
    } else if (route === 'deal') {
      tip('.panel.form .tag','حالة التعاون','راجعي الحالة وتفاصيل المنتج والأجر وموعد التسليم قبل أي قرار.');
      tip('.dealActions:has([value="3"])','قبول أو رفض','القبول بيتيح للبراند فتح واتساب برصيد التواصل. لو الدعوة مش مناسبة اختاري رفض. كل زر بينفّذ القرار فورًا بعد الجولة.');
      tip('form:has(input[name=counter])','عايزة تغيّري الأجر؟','اكتبي الأجر المقترح بالجنيه وأضيفي ملاحظاتك، وبعدها اضغطي طلب تعديل واستني رد البراند.');
      tip('.dealActions [value="5"]','إلغاء التقديم','لو مش هتقدري تنفّذي المطلوب تقدري تلغي تقديمك من هنا.');

    } else if (route === 'people') {
      tip('form.tools','مين مناسبة للبراند؟','ضيّق البحث بالتخصص والمحافظة، وبعدها اضغط بحث.');
      if (document.querySelector('.tiles article')) {
        tip('.tiles article button','شوف شغلها الأول','افتح البروفايل وراجع نماذج الفيديو والسعر قبل ما تبعت الدعوة.');
      } else {
        tip('.tiles p','مفيش نتائج حاليًا','لو محدّد فلاتر جرّب تمسحها، أو ارجع لطرق التعاون واختار نشر حملة.');
      }
    } else if (route === 'person') {
      tip('.panel.form h3','راجع البروفايل','قارن التخصص والسعر، وانزل لنماذج الشغل عشان تشوف أسلوب التصوير.');
      tip('[data-go^="invite/"]','دعوة خاصة','افتح نموذج الدعوة واكتب المطلوب والأجر وموعد التسليم. الدعوة بتوصل لصانعة المحتوى دي بس.');
    } else if (route === 'plans') {
      tip('.prices','اختار الباقة','النشر والدعوات مجانًا. اختار عدد التواصلات وراجع السعر قبل الدفع.');
      tip('#transfer .action','الدفع عن طريق InstaPay','بعد التحويل ارجع لنفس الصفحة عشان ترفع الإيصال.');
      tip('#transfer input[type=file]','مراجعة الإيصال','ارفع الإيصال وابعت الطلب للإدارة. بعد التفعيل افتح «إزاي أبدأ تعاون؟» من قائمة حسابك.');
    } else {
      const direct = route === 'invite';
      tip('#id_title',direct?'عنوان الدعوة':'اسم الحملة','اكتب عنوان واضح زي «فيديو تجربة غسول للوجه» واختار التخصص المناسب.');
      tip('#id_description','تفاصيل المحتوى','وضّح المنتج وفكرة الفيديو ومدته واللقطات المطلوبة وحقوق الاستخدام.');
      tip('#id_price','الأجر ونوع الفيديو','اكتب أجر الفيديو بالجنيه وحدد نوعه. راجع أي بيانات اتملّت تلقائيًا.');
      tip('#id_delivery','موعد التسليم','اختار اليوم اللي محتاج تستلم فيه المحتوى.');
      if (!direct) tip('#id_quantity','عدد المشاركات','حدّد عدد صانعات المحتوى وآخر يوم للتقديم قبل التسليم.');
      tip('form.panel.form button.solid',direct?'إرسال الدعوة':'نشر الحملة',direct?
        'راجع التفاصيل واضغط إرسال الدعوة بنفسك. تابع الرد من الدعوات المرسلة، وواتساب هيتاح بعد الاتفاق وفتح التواصل.':
        'بعد ما تكمّل البيانات اضغط نشر الحملة أو احفظ مسودة. تابع حالة النشر من حملاتي وراجع المتقدمات من طلبات التقديم.');
    }
    if (tips.length) {
      const tour=window.driver.js.driver({steps:tips,disableActiveInteraction:creatorRoute || !!follow || !!accepted, showProgress:true, progressText:'{{current}} من {{total}}',
        nextBtnText:'التالي',prevBtnText:'السابق',doneBtnText:'تمام',popoverClass:'tallaGuide',
        animate:!matchMedia('(prefers-reduced-motion: reduce)').matches,
        onPopoverRender: pop=>{pop.closeButton.textContent='تخطي';pop.closeButton.setAttribute('aria-label','تخطي الجولة')}});
      document.querySelector('#explain').onclick=()=>tour.drive();
      const key = accepted ? 'talla:contact:' + accepted.dataset.owner + ':' +
        (accepted.dataset.accepted ? (document.querySelector('.contactPeer a')?'ready':'missing') : (document.querySelector('.noRequests')?'empty':'list')) : follow && 'talla:review:1:' + follow.dataset.follow + ':' + route + ':' + (detail?.dataset.source || '') + ':' +
        (detail?.dataset.status || (document.querySelector('.item[data-response]') ? 'items' : 'empty'));
      let auto = !follow || follow.dataset.auto === '1';
      if (accepted) {
        auto = accepted.dataset.replayGuide === 'accepted';
        try {
          if (accepted.dataset.accepted) localStorage.setItem('talla:accepted:' + accepted.dataset.owner + ':' + accepted.dataset.accepted,'seen');
        } catch {}
      }
      if (follow || accepted) {
        try { auto ||= !localStorage.getItem(key); } catch {}
      }
      if (auto && !document.querySelector('.errorlist') && !location.search.includes('&') && !performance.getEntriesByType('navigation').some(e=>e.type==='back_forward')) {
        if (follow || accepted) { try {localStorage.setItem(key,'seen')} catch {} }
        tour.drive();
      }
    }
    return;
  }
  const root = document.querySelector('[data-tour]')?.closest('[data-role]');
  if (!root || !window.driver?.js) return;
  const creator = root.dataset.role === 'creator';
  const editing = root.classList.contains('editProfile');
  const key = 'talla:guide:1:' + root.dataset.user + ':' + (editing ? 'profile' : 'home');
  const onboarding = editing && root.dataset.onboarding;
  const steps = [];
  function step(element, title, description) {
    if (document.querySelector(element)) steps.push({element, popover: {title, description}});
  }
  if (editing) {
    step('#identity','الاسم ورقم واتساب','اختار الدولة من القائمة واكتب رقم واتساب المحلي. واتساب متاح بعد الاتفاق وفتح التواصل.');
    step('#about',creator?'إيه اللي بيميّز شغلك؟':'عرّفنا بالبراند',creator?'اختاري صورة واضحة واكتبي سطرين عن نوع الفيديوهات اللي بتحبي تصوّريها.':'ارفع اللوجو واكتب نبذة قصيرة عن منتجاتك ونوع المحتوى اللي بتدور عليه.');
    if (creator) step('#work','خلّي الوصول ليكي أسهل','افتحي قائمة المحافظة وابحثي باسمها، وبعدها حددي تخصصك وخبرتك. تقدري تسيبي السعر فاضي لو بيتغير حسب المطلوب.');
    if (creator) step('#socials','حساباتك على السوشيال','الخطوة دي اختيارية. ضيفي رابط حسابك أو اسم المستخدم مع @. الروابط بتظهر للبراندات قبل قبول التعاون.');
    step('#saveProfile','احفظ التغييرات',creator?'احفظي بياناتك الأول، وبعدين ارفعي نموذج شغل من القسم اللي تحت.':'بعد الحفظ تقدر تختار صانعة محتوى من صفحة اكتشف المواهب.');
    if (creator) step('#sampleCount','نماذج شغلك','تقدري تضيفي لحد ٣ فيديوهات. لو وصلتي للحد، استبدلي فيديو أو احذفي واحد علشان تضيفي غيره.');
  } else {
    step('.start',creator?'ابدئي من بروفايلك':'جهّز حساب البراند',creator?'من هنا هتعرفي إيه اللي ناقص بروفايلك. كمّلي البيانات علشان البراند يعرف أسلوبك.':'أضف اللوجو ونبذة عن البراند علشان صانعات المحتوى يعرفوا مين بيدعوهم.');
    step('.start .secondary',creator?'اختاري حملة مناسبة':'اختار بنفسك',creator?'راجعي المطلوب والأجر وموعد التسليم قبل التقديم.':'تصفّح نماذج الشغل وابعت دعوة مباشرة لصانعة المحتوى المناسبة.');
    if (!creator) step('.inner [data-go="new/"]','أو انشر حملة','حدّد الميزانية والمطلوب واستقبل طلبات التقديم في مكان واحد.');
    step('.metrics','تابع الطلبات',creator?'اضغطي على الأرقام علشان تراجعي دعواتك وتقديماتك.':'اضغط على الإحصائيات لمراجعة الحملات والطلبات والتعاونات.');
    step('.account summary','قائمة حسابك','من هنا تقدر تعدّل الملف، تعيد الجولة أو تسجّل خروجك.');
  }
  const profile = document.querySelector('#editProfile');
  const upload = document.querySelector('#uploadSample');
  if (onboarding && !creator) {
    const [identity,about,save] = steps;
    identity.popover.title = 'أهلاً بيك في طلّة';
    identity.popover.description = 'اكتب اسم البراند بدل اسمك الشخصي واختار الدولة واكتب رقم واتساب المحلي.';
    for (const item of [identity,about]) {
      item.popover.onNextClick = () => {
        const invalid = document.querySelector(item.element).querySelector(':invalid');
        if (invalid) return invalid.reportValidity();
        guide.moveNext();
      };
    }
    save.popover.description = 'احفظ بيانات البراند عشان تختار بين نشر حملة مفتوحة ودعوة صانعة محتوى بالاسم.';
    save.popover.onNextClick = () => profile.requestSubmit();
  }
  if (onboarding && creator) {
    const [identity, about, work, socials, save, video] = steps;
    identity.popover.title = 'أهلاً بيكي في طلّة';
    identity.popover.description = 'راجعي اسمك واختاري الدولة واكتبي رقم واتساب المحلي. تقدري تعدّلي البيانات هنا قبل ما تضغطي التالي.';
    for (const current of [identity, about, work, socials]) {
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
    if (upload) {
      video.element = '#uploadSample';
      video.popover.description = 'اختاري فيديو أو أكتر من تصويرك واضغطي رفع الملفات المختارة. الحد الأقصى ٣ فيديوهات. تقدري كمان ترفعيه بعدين من نماذج شغلي.';
      video.popover.nextBtnText = 'هرفعه بعدين';
      video.popover.onNextClick = () => {
        if (upload.elements.video.files.length) upload.requestSubmit(upload.querySelector('[name=upload]'));
        else guide.moveNext();
      };
    }
    step('.profileHeading','بياناتك اتحفظت',root.querySelector('progress').value === root.querySelector('progress').max
      ? 'كمّلتي البروفايل. تعالي نشوف إزاي تقدّمي على حملة وتردّي على دعوة.'
      : 'تقدري تكمّلي باقي الخطوات في أي وقت من الملف الشخصي.');
    steps.at(-1).popover.onNextClick = () => location.assign('/panel/?guide=choose');
    for (const form of [profile, upload].filter(Boolean)) {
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
    prevBtnText:'السابق', doneBtnText:onboarding?(creator?'الحملات والدعوات':'حفظ ومتابعة'):'تمام', popoverClass:'tallaGuide',
    stageRadius:15, stagePadding:5, overlayOpacity:.48,
    onPopoverRender: pop => {
      if (creator && upload && onboarding && steps[guide.getActiveIndex()]?.element === '#uploadSample') {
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
    start({start:0, video:steps.length-2, finish:steps.length-1, correct:Math.max(0,correction)}[onboarding]);
  } else if (replay || (!showingAcceptance && first && !editing && root.querySelector('progress'))) start();
})();

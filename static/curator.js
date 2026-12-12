(() => {
  const tabs=[...document.querySelectorAll('[data-tab]')];
  if(!tabs.length)return;
  const valid=new Set(tabs.map(tab=>tab.dataset.tab));
  const storageKey='mathed-curator-active-panel';
  let saved='overview';
  try{saved=sessionStorage.getItem(storageKey)||saved;}catch{}
  function select(id,{focus=false,hash=true}={}){
    if(!valid.has(id))id='overview';
    tabs.forEach(tab=>{const selected=tab.dataset.tab===id;tab.classList.toggle('active',selected);tab.setAttribute('aria-selected',String(selected));tab.tabIndex=selected?0:-1;document.getElementById(tab.getAttribute('aria-controls')).hidden=!selected;if(selected&&focus)tab.focus();});
    try{sessionStorage.setItem(storageKey,id);}catch{}
    if(hash)history.replaceState(null,'','#'+id);
  }
  const requested=location.hash.slice(1);
  select(valid.has(requested)?requested:saved,{hash:false});
  tabs.forEach((tab,index)=>{
    tab.addEventListener('click',()=>select(tab.dataset.tab));
    tab.addEventListener('keydown',event=>{
      let next;
      if(['ArrowDown','ArrowRight'].includes(event.key))next=(index+1)%tabs.length;
      if(['ArrowUp','ArrowLeft'].includes(event.key))next=(index-1+tabs.length)%tabs.length;
      if(event.key==='Home')next=0;
      if(event.key==='End')next=tabs.length-1;
      if(next!==undefined){event.preventDefault();select(tabs[next].dataset.tab,{focus:true});}
    });
  });
  window.addEventListener('hashchange',()=>select(location.hash.slice(1),{hash:false}));
  document.querySelectorAll('[data-open]').forEach(button=>button.addEventListener('click',()=>{
    select(button.dataset.open);
    if(matchMedia('(max-width:850px)').matches)document.querySelector('.curator-breadcrumb').scrollIntoView({behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'instant':'smooth',block:'start'});
  }));
  document.querySelectorAll('[data-keep-panel]').forEach(form=>form.addEventListener('submit',event=>{
    if(form.hasAttribute('data-confirm-delete')&&!confirm('Оқушы мен оның оқу нәтижелері өшіріледі. Жалғастыру керек пе?')){event.preventDefault();return;}
    try{sessionStorage.setItem(storageKey,form.dataset.keepPanel);}catch{}
    const submit=form.querySelector('button[type=submit]');if(submit){submit.disabled=true;submit.textContent='Өңделіп жатыр…';}
  }));
  window.addEventListener('pageshow',event=>{if(event.persisted)location.reload();});
  const password=document.getElementById('student-password');
  document.getElementById('toggle-student-password').addEventListener('click',event=>{
    const shown=password.type==='password';password.type=shown?'text':'password';event.currentTarget.setAttribute('aria-pressed',String(shown));event.currentTarget.setAttribute('aria-label',shown?'Парольді жасыру':'Парольді көрсету');
  });
  const type=document.getElementById('material-type'),file=document.getElementById('material-file'),link=document.getElementById('material-link');
  function fileMode(){const isLink=type.value==='link';document.getElementById('curator-file-zone').hidden=isLink;document.getElementById('curator-link-zone').hidden=!isLink;file.disabled=isLink;file.required=!isLink;link.disabled=!isLink;link.required=isLink;file.accept=({video:'video/*',pdf:'.pdf,application/pdf',word:'.doc,.docx,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document'})[type.value]||'';}
  type.addEventListener('change',fileMode);fileMode();
  file.addEventListener('change',()=>{const f=file.files[0];document.getElementById('upload-file-caption').textContent=f?`${f.name} · ${(f.size/1024/1024).toFixed(1)} МБ`:'Бейнесабақ, PDF немесе Word құжаты';});
  const category=document.getElementById('material-category'),parent=document.getElementById('parent-material');
  function filterParents(){[...parent.options].forEach(o=>{if(o.dataset.category){o.hidden=o.dataset.category!==category.value;o.disabled=o.hidden;}});if(parent.selectedOptions[0]?.disabled)parent.value='';}
  category.addEventListener('change',filterParents);filterParents();
  function bindSearch(inputId,rowSelector,emptyId,countId,label){
    const input=document.getElementById(inputId),rows=[...document.querySelectorAll(rowSelector)];
    input.addEventListener('input',()=>{const query=input.value.trim().toLocaleLowerCase();let count=0;rows.forEach(row=>{const show=row.textContent.toLocaleLowerCase().includes(query);row.hidden=!show;if(show)count++;});document.getElementById(emptyId).hidden=count>0;document.getElementById(countId).textContent=`${count} ${label}`;});
  }
  bindSearch('student-search','[data-student-row]','student-empty','student-count','оқушы');
  bindSearch('material-search','[data-material-row]','material-empty','material-count','материал');
  const noticeTitle=document.getElementById('notice-title'),noticeMessage=document.getElementById('notice-message');
  noticeTitle.addEventListener('input',()=>document.getElementById('notice-preview-title').textContent=noticeTitle.value||'Хабарландыру тақырыбы');
  noticeMessage.addEventListener('input',()=>document.getElementById('notice-preview-message').textContent=noticeMessage.value||'Хабарламаңыздың алдын ала көрінісі осында.');
})();

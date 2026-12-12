(() => {
  if (window.renderMathInElement) {
    renderMathInElement(document.querySelector('main') || document.body, {
      delimiters: [{left:'$$',right:'$$',display:true},{left:'$',right:'$',display:false},{left:'\\(',right:'\\)',display:false}],
      throwOnError:false, trust:false
    });
  }
  const form=document.querySelector('#test-form');
  if (!form) return;
  const clock=document.querySelector('#test-clock'), status=document.querySelector('#save-status');
  const remaining=Number(form.dataset.remaining), start=performance.now(), wallStart=Date.now();
  let submitting=false, saving=Promise.resolve();
  const seconds=()=>Math.max(0,Math.ceil(remaining-Math.max(performance.now()-start,Date.now()-wallStart)/1000));
  function progress(){
    const answered=form.querySelectorAll('input[type=radio]:checked').length;
    const total=form.querySelectorAll('.question').length;
    document.querySelector('#test-progress').textContent=`${answered} / ${total} жауап берілді`;
  }
  function save(){
    if(submitting || seconds()===0) return;
    const data=new FormData(form);
    status.textContent='Сақталуда…';
    saving=saving.catch(()=>{}).then(async()=>{
      const response=await fetch('/tests/save-answers',{method:'POST',body:data,credentials:'same-origin'});
      if(response.status===409) return;
      if(!response.ok) throw Error('save');
      status.textContent='Жауаптар сақталды';
    }).catch(()=>{status.textContent='Байланысты тексеріңіз. Жауаптар әлі сақталмады.';});
  }
  async function finish(){
    if(submitting) return;
    submitting=true;
    clock.textContent='00:00';
    status.textContent='Уақыт аяқталды. Сақталған жауаптар жіберілуде…';
    await Promise.race([saving,new Promise(resolve=>setTimeout(resolve,2000))]);
    form.noValidate=true;
    HTMLFormElement.prototype.submit.call(form);
  }
  function tick(){
    const s=seconds();
    clock.textContent=`${Math.floor(s/60).toString().padStart(2,'0')}:${(s%60).toString().padStart(2,'0')}`;
    clock.classList.toggle('urgent',s<=300);
    if(s===0) finish();
  }
  form.addEventListener('change',()=>{progress();save();});
  form.addEventListener('submit',()=>{submitting=true;});
  document.addEventListener('visibilitychange',tick);
  window.addEventListener('pageshow',event=>{if(event.persisted) location.reload();});
  setInterval(tick,500);
  progress();tick();
})();

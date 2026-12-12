(() => {
  const form=document.getElementById('method-form'); if(!form)return;
  const clock=document.getElementById('method-clock'), status=document.getElementById('method-save');
  const initial=Number(form.dataset.remaining), start=performance.now(), wall=Date.now();
  let submitting=false, pending=Promise.resolve();
  const seconds=()=>Math.max(0,Math.ceil(initial-Math.max(performance.now()-start,Date.now()-wall)/1000));
  function progress(){
    const done=[...form.querySelectorAll('.method-question')].filter(q=>q.querySelector('input:checked')).length;
    document.getElementById('method-progress').textContent=`${done} / 20 жауап берілді`;
  }
  function save(){
    if(submitting||!seconds())return;
    const data=new FormData(form);status.textContent='Сақталуда…';
    pending=pending.catch(()=>{}).then(async()=>{
      const response=await fetch(form.dataset.save,{method:'POST',body:data,credentials:'same-origin'});
      if(response.status===409)return;
      if(!response.ok)throw new Error('save');
      status.textContent='Жауаптар сақталды';
    }).catch(()=>{status.textContent='Жауаптар әлі сақталмады. Интернет байланысын тексеріңіз.';});
  }
  async function submit(expired){
    if(submitting)return;submitting=true;
    document.getElementById('method-submit-status').textContent=expired?'Уақыт аяқталды. Сақталған жауаптар жіберілуде…':'Нәтиже есептелуде…';
    form.querySelector('button[type=submit]').disabled=true;
    await Promise.race([pending,new Promise(resolve=>setTimeout(resolve,2000))]);
    HTMLFormElement.prototype.submit.call(form);
  }
  function tick(){const s=seconds();clock.textContent=`${Math.floor(s/60).toString().padStart(2,'0')}:${(s%60).toString().padStart(2,'0')}`;clock.classList.toggle('urgent',s<=300);if(!s)submit(true);}
  form.addEventListener('change',()=>{progress();save();});
  form.addEventListener('submit',event=>{event.preventDefault();submit(false);});
  document.addEventListener('visibilitychange',tick);
  window.addEventListener('pageshow',event=>{if(event.persisted)location.reload();});
  setInterval(tick,500);progress();tick();
})();

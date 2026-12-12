(() => {
  'use strict';
  let busy=false;
  let shown='';
  function showWarning(warning){
    if(!warning||warning.key===shown)return;
    shown=warning.key;
    try{if(sessionStorage.getItem('mathed-device-warning')===shown)return;}catch{}
    document.getElementById('device-warning-banner')?.remove();
    const box=document.createElement('aside');box.id='device-warning-banner';box.className='device-warning-banner';box.setAttribute('role','alert');
    const heading=document.createElement('strong');heading.textContent='Ескерту';
    const message=document.createElement('p');message.textContent=warning.message;
    const close=document.createElement('button');close.type='button';close.textContent='Түсіндім';
    close.addEventListener('click',()=>{try{sessionStorage.setItem('mathed-device-warning',warning.key);}catch{}box.remove();});
    box.append(heading,message,close);document.body.append(box);
  }
  async function check(){
    if(document.hidden||busy)return;busy=true;
    try{const response=await fetch('/device-access/pulse',{credentials:'same-origin',cache:'no-store',headers:{Accept:'application/json'}});if(response.status===401||response.status===403){const data=await response.json();if(data.code==='account_banned')location.replace('/account-blocked');else if(data.code==='session_replaced')location.replace('/device-session-ended');else if(data.code==='login_required')location.replace('/login');}else if(response.ok){showWarning((await response.json()).warning);}}
    catch{}finally{busy=false;}
  }
  check();let timer=setInterval(check,7000);
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)check();});
  window.addEventListener('focus',check);
  window.addEventListener('pagehide',()=>clearInterval(timer));
  window.addEventListener('pageshow',event=>{if(event.persisted){clearInterval(timer);timer=setInterval(check,7000);check();}});
})();

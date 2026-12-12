(() => {
  'use strict';
  const form=document.getElementById('dm-compose');if(!form)return;
  const history=document.getElementById('dm-history'),list=document.getElementById('dm-message-list'),input=document.getElementById('dm-body'),button=form.querySelector('button[type=submit]'),status=document.getElementById('dm-status'),older=document.getElementById('dm-older'),jump=document.getElementById('dm-jump');
  const token=form.elements.csrf_token.value;
  let polling=false,sending=false,reading=false,readThrough=0,hasNew=false,nonce=form.elements.nonce.value,nonceText=null;
  let last=Math.max(0,...[...list.children].map(e=>Number(e.dataset.id)));
  const nearBottom=()=>history.scrollHeight-history.scrollTop-history.clientHeight<90;
  function bottom(){history.scrollTop=history.scrollHeight;jump.hidden=true;hasNew=false;}
  function badge(count){document.querySelectorAll('[data-message-unread]').forEach(el=>{el.textContent=count>99?'99+':String(count);el.hidden=!count;});}
  function create(message){
    if(list.querySelector(`[data-id="${message.id}"]`))return null;
    const article=document.createElement('article');article.className='dm-message '+(message.mine?'dm-mine':'dm-theirs');article.dataset.id=message.id;article.dataset.mine=message.mine?'1':'0';
    const bubble=document.createElement('div');bubble.className='dm-bubble';const p=document.createElement('p');p.textContent=message.text;const meta=document.createElement('div');meta.className='dm-message-meta';const time=document.createElement('time');time.textContent=message.time;meta.append(time);
    if(message.mine){const receipt=document.createElement('span');receipt.className='dm-receipt';receipt.textContent=message.read?'Оқылды ✓✓':'Жіберілді ✓';meta.append(receipt);}
    bubble.append(p,meta);article.append(bubble);document.getElementById('dm-start').hidden=true;return article;
  }
  async function json(url,options={}){
    const response=await fetch(url,{credentials:'same-origin',...options});
    if(response.redirected||response.status===401)throw Error('Сессия аяқталды. Кабинетке қайта кіріңіз. Жазған мәтініңіз осы бетте сақтаулы.');
    let data;try{data=await response.json();}catch{throw Error('Байланыс үзілді. Жазған мәтініңізді жоғалтпай, қайта жіберіп көріңіз.');}
    if(!response.ok)throw Error(data.error||'Сұрау орындалмады. Қайта көріңіз.');return data;
  }
  function post(url,data){return json(url,{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':token},body:JSON.stringify(data)});}
  async function markRead(){
    if(document.hidden||!nearBottom()||reading||last<=readThrough||!last)return;
    reading=true;const through=last;
    try{const result=await post(form.dataset.read,{through});readThrough=through;badge(result.unread);document.querySelectorAll('[data-dm-thread-unread]').forEach(e=>e.hidden=true);}catch{ /* Poll will retry without interrupting composition. */ }finally{reading=false;}
  }
  async function poll(){
    if(document.hidden||polling)return;polling=true;
    try{
      let more=true,loops=0;
      while(more&&loops++<4){const data=await json(form.dataset.api+'?after='+last);const stick=nearBottom();for(const m of data.messages){const el=create(m);if(el)list.append(el);last=Math.max(last,m.id);if(!m.mine&&el)hasNew=true;}
        list.querySelectorAll('.dm-mine').forEach(el=>{if(Number(el.dataset.id)<=data.read_through)el.querySelector('.dm-receipt').textContent='Оқылды ✓✓';});badge(data.unread);if(stick)bottom();else if(hasNew)jump.hidden=false;more=data.more;}
      if(status.dataset.kind==='connection'){status.textContent='';status.dataset.kind='';}await markRead();
    }catch(error){if(status.dataset.kind!=='send'){status.dataset.kind='connection';status.textContent=error.message;}}finally{polling=false;}
  }
  form.addEventListener('submit',async event=>{
    event.preventDefault();if(sending)return;if(!input.value.trim()){status.dataset.kind='send';status.textContent='Хабарлама мәтінін жазыңыз.';input.focus();return;}
    if(nonceText!==null&&nonceText!==input.value){nonce=crypto.randomUUID();}nonceText=input.value;
    sending=true;button.disabled=true;status.textContent='';status.dataset.kind='send';
    const sent=input.value;
    try{await post(form.action,{body:sent,nonce});if(input.value===sent)input.value='';nonce=crypto.randomUUID();nonceText=null;form.elements.nonce.value=nonce;status.dataset.kind='';document.getElementById('dm-length').textContent=input.value.length+' / 3000';bottom();await poll();}
    catch(error){status.textContent=error.message;}
    finally{sending=false;button.disabled=false;input.focus();}
  });
  input.addEventListener('input',()=>document.getElementById('dm-length').textContent=input.value.length+' / 3000');
  input.addEventListener('keydown',event=>{if((event.ctrlKey||event.metaKey)&&event.key==='Enter'){event.preventDefault();form.requestSubmit();}});
  older.addEventListener('click',async()=>{older.disabled=true;const first=list.firstElementChild;if(!first){older.disabled=false;return;}try{const previous=history.scrollHeight;const data=await json(form.dataset.api+'?before='+first.dataset.id);const fragment=document.createDocumentFragment();for(const m of data.messages){const el=create(m);if(el)fragment.append(el);}list.prepend(fragment);older.hidden=!data.more;history.scrollTop+=history.scrollHeight-previous;}catch(error){status.textContent=error.message;}finally{older.disabled=false;}});
  jump.addEventListener('click',()=>{bottom();markRead();});
  history.addEventListener('scroll',()=>{if(nearBottom()){jump.hidden=true;hasNew=false;markRead();}},{passive:true});
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll();});
  bottom();markRead();poll();let timer=setInterval(poll,5000);window.addEventListener('pagehide',()=>clearInterval(timer));window.addEventListener('pageshow',event=>{if(event.persisted){clearInterval(timer);timer=setInterval(poll,5000);poll();}});
})();

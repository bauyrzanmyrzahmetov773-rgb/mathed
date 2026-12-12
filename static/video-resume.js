(() => {
  const sequence = document.getElementById('lesson-sequence');
  if (!sequence) return;
  const endpoint = `/api/learning/video/${sequence.dataset.lesson}`;
  const token = document.querySelector('meta[name="csrf-token"]')?.content;
  const panel = document.createElement('div'); panel.className = 'video-resume'; panel.hidden = true;
  const label = document.createElement('span'); label.setAttribute('role', 'status');
  const restart = document.createElement('button'); restart.type = 'button'; restart.textContent = 'Басынан көру';
  panel.append(label, restart); document.querySelector('.player')?.after(panel);
  const saved = fetch(endpoint, {cache:'no-store'}).then(r => {if(!r.ok)throw Error();return r.json();}).catch(() => null);
  function clock(seconds) {const s=Math.floor(seconds); return `${Math.floor(s/60)}:${String(s%60).padStart(2,'0')}`;}
  let adapter, source, ready=false, ended=false, saving=false, queued=false;
  async function save() {
    if (!ready || !source || !adapter) return;
    if (saving) {queued=true;return;}
    const duration=adapter.duration(), position=ended?0:adapter.time();
    if (!Number.isFinite(position)||!Number.isFinite(duration)||duration<=0) return;
    saving=true;
    try {
      const response=await fetch(endpoint,{method:'POST',keepalive:true,headers:{'Content-Type':'application/json','X-CSRF-Token':token},body:JSON.stringify({source,position:Math.max(0,Math.min(position,duration)),duration})});
      if(!response.ok)throw Error();
      label.textContent=ended?'Бейнесабақ аяқталды.':`Тоқтаған жеріңіз сақталды: ${clock(position)}`;
    } catch (_) {label.textContent='Тоқтаған жеріңіз сақталмады. Интернет байланысын тексеріңіз.';}
    finally {panel.hidden=false;saving=false;if(queued){queued=false;save();}}
  }
  async function attach(a) {
    adapter=a;
    const data=await saved;
    if(!data){panel.hidden=false;label.textContent='Сақталған уақыт жүктелмеді. Бетті жаңартып көріңіз.';return;}
    source=data.source;
    if(data.position>0){await a.restore(data.position);label.textContent=`Бейне ${clock(data.position)} уақытынан жалғасады.`;panel.hidden=false;}
    ready=true;
    restart.onclick=async()=>{ended=false;await a.restore(0);save();};
    setInterval(()=>{if(a.playing())save();},10000);
    document.addEventListener('visibilitychange',()=>{if(document.hidden){a.pause();save();}});
    window.addEventListener('pagehide',()=>{a.pause();save();});
  }
  window.MathEdResume={
    native(video) {
      const start=()=>attach({time:()=>video.currentTime,duration:()=>video.duration,playing:()=>!video.paused,pause:()=>video.pause(),restore:t=>{video.currentTime=Math.min(t,Math.max(0,video.duration-1));}});
      if(video.readyState>=1)start();else video.addEventListener('loadedmetadata',start,{once:true});
      video.addEventListener('pause',()=>save());
      video.addEventListener('play',()=>ended=false);
      video.addEventListener('ended',()=>{ended=true;save();});
    },
    youtube(player) {
      attach({time:()=>player.getCurrentTime(),duration:()=>player.getDuration(),playing:()=>player.getPlayerState()===1,pause:()=>player.pauseVideo(),restore:t=>{player.cueVideoById({videoId:player.getVideoData().video_id || document.querySelector('.youtube-lesson-player').src.split('/embed/')[1].split('?')[0],startSeconds:t});}});
    },
    state(state) {if(state===1)ended=false;if(state===0){ended=true;save();}else if(state===2)save();}
  };
})();

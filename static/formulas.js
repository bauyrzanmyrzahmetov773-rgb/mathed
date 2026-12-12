(() => {
  const render = node => {
    if (window.renderMathInElement) window.renderMathInElement(node, {
      delimiters: [{left:'$$',right:'$$',display:true},{left:'\\[',right:'\\]',display:true},{left:'\\(',right:'\\)',display:false},{left:'$',right:'$',display:false}],
      throwOnError:false, trust:false, strict:'ignore'
    });
  };
  document.querySelectorAll('.formula-content .formula-text').forEach(render);
  document.querySelectorAll('.formula-image-link').forEach(link => {
    const img=link.querySelector('img'); if(!img)return;
    const status=document.createElement('p');status.className='formula-load-status';status.setAttribute('role','status');
    const retry=document.createElement('button');retry.type='button';retry.className='button secondary small';retry.textContent='Қайта жүктеу';retry.hidden=true;
    link.after(status,retry);
    const loading=()=>{status.hidden=false;status.textContent='Формула жүктелуде…';retry.hidden=true;img.classList.add('formula-loading');};
    const done=()=>{if(!img.naturalWidth){failed();return;}status.hidden=true;retry.hidden=true;img.classList.remove('formula-loading');};
    const failed=()=>{status.hidden=false;status.textContent='Сурет жүктелмеді. Қайта жүктеп көріңіз.';retry.hidden=false;img.classList.remove('formula-loading');};
    img.addEventListener('load',done);img.addEventListener('error',failed);
    retry.addEventListener('click',()=>{loading();const url=new URL(img.src,location.href);url.searchParams.set('retry',Date.now());img.loading='eager';img.src=url.href;});
    const details=link.closest('details');
    const reveal=()=>{if(details.open){img.loading='eager';if(img.complete&&img.naturalWidth)done();else if(img.complete)failed();else loading();}};
    loading();if(img.complete&&img.naturalWidth)done();
    if(details){details.addEventListener('toggle',reveal);reveal();}
  });
  const search = document.getElementById('formula-search');
  if (search) search.addEventListener('input', () => {
    const query = search.value.trim().toLocaleLowerCase(); let found = 0;
    document.querySelectorAll('.formula-topic').forEach(topic => { topic.hidden = !topic.dataset.title.includes(query); if (!topic.hidden) found++; });
    document.getElementById('formula-empty').hidden = found > 0;
  });
  // Hover previews on a mouse; native details remains keyboard/touch operable.
  document.querySelectorAll('.formula-topic details').forEach(details => {
    let timer;
    details.querySelector('summary').addEventListener('pointerenter', e => {
      if (e.pointerType === 'mouse' && matchMedia('(hover:hover) and (pointer:fine)').matches && !details.open)
        timer = setTimeout(() => { details.open = true; }, 450);
    });
    details.querySelector('summary').addEventListener('pointerdown', () => clearTimeout(timer));
    details.addEventListener('pointerleave', () => clearTimeout(timer));
  });
  const body = document.getElementById('edit-body');
  if (body) {
    const preview = document.getElementById('formula-preview');
    const update = () => { preview.textContent = body.value; render(preview); };
    body.addEventListener('input', update); update();
    let urls = [];
    document.getElementById('edit-images').addEventListener('change', e => {
      urls.forEach(URL.revokeObjectURL); urls = [];
      const container = document.getElementById('formula-image-preview'); container.replaceChildren();
      for (const file of Array.from(e.target.files).slice(0,6)) {
        const img = document.createElement('img'); img.src = URL.createObjectURL(file); urls.push(img.src); img.alt = file.name; container.append(img);
      }
    });
  }
})();

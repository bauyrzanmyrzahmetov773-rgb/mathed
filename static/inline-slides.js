import * as pdfjs from '/static/pdfjs/pdf.mjs';
pdfjs.GlobalWorkerOptions.workerSrc='/static/pdfjs/pdf.worker.mjs';
for(const viewer of document.querySelectorAll('[data-pdf]')){
const canvas=viewer.querySelector('canvas'),counter=viewer.querySelector('[data-counter]'),prev=viewer.querySelector('[data-prev]'),next=viewer.querySelector('[data-next]');let page=1,doc,busy=false;
async function render(){if(busy)return;busy=true;prev.disabled=next.disabled=true;try{const p=await doc.getPage(page),v=p.getViewport({scale:1.6});canvas.width=v.width;canvas.height=v.height;await p.render({canvasContext:canvas.getContext('2d'),viewport:v}).promise;counter.textContent=page+' / '+doc.numPages;canvas.setAttribute('aria-label',page+'-слайд');}catch(e){viewer.querySelector('[data-error]').hidden=false;}finally{busy=false;prev.disabled=page===1;next.disabled=page===doc.numPages;}}
prev.onclick=()=>{if(!busy&&page>1){page--;render();}};next.onclick=()=>{if(!busy&&page<doc.numPages){page++;render();}};
viewer.querySelector('[data-full]').onclick=()=>{if(document.fullscreenElement)document.exitFullscreen();else viewer.requestFullscreen?.();};
try{doc=await pdfjs.getDocument(viewer.dataset.pdf).promise;await render();}catch(e){counter.textContent='';viewer.querySelector('[data-error]').hidden=false;}
}

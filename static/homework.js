(() => {
  'use strict';
  const builder = document.getElementById('hw-quiz-builder');
  const add = document.getElementById('hw-add-question');
  const make = (tag, cls, text) => { const el=document.createElement(tag); if(cls) el.className=cls; if(text) el.textContent=text; return el; };
  let serial = 0;
  function renumber() {
    [...builder.children].forEach((card,i) => card.querySelector('h3').textContent = `${i+1}-сұрақ`);
    add.textContent = builder.children.length ? '＋ Сұрақ қосу' : '＋ Тест қосу';
    add.disabled = builder.children.length >= 50;
  }
  function question(data={text:'',options:['','','','',''],correct:null}) {
    if (builder.children.length >= 50) return;
    const id=++serial, card=make('section','hw-question'), head=make('div','hw-section-head');
    head.append(make('h3'));
    const remove=make('button','hw-small-button','Сұрақты алып тастау'); remove.type='button';
    remove.addEventListener('click',()=>{card.remove();renumber();}); head.append(remove); card.append(head);
    const label=make('label','','Сұрақ мәтіні'), text=make('textarea'); text.required=true; text.maxLength=3000; text.rows=2; text.value=data.text; text.placeholder='Сұрақты жазыңыз'; text.dataset.questionText='1';label.append(text);card.append(label);
    card.append(make('p','hw-option-head','Жауап нұсқаларын жазыңыз. Дұрыс жауаптың қасына белгі қойыңыз.'));
    const options=make('div','hw-builder-options'); card.append(options);
    const controls=make('div','hw-section-head'), more=make('button','hw-small-button','+'); more.type='button';more.setAttribute('aria-label','Жауап қосу');more.title='Жауап қосу';controls.append(more);card.append(controls);
    function update() {
      [...options.children].forEach((row,i)=>{
        row.querySelector('input[type=radio]').value=i;
        row.querySelector('input[type=text]').placeholder=`${'ABCDE'[i]} — жауап нұсқасы`;
        row.querySelector('input[type=text]').setAttribute('aria-label',`${'ABCDE'[i]} жауап нұсқасы`);
      });
    }
    function option(value='', selected=false) {
      if(options.children.length>=5)return;
      const row=make('div','hw-builder-option'), choice=make('label'), radio=make('input');radio.type='radio';radio.name=`correct_${id}`;radio.required=true;radio.checked=selected;
      choice.append(radio,make('span','','Дұрыс'));const valueInput=make('input');valueInput.type='text';valueInput.required=true;valueInput.maxLength=1000;valueInput.value=value;
      const del=make('button','hw-small-button','−');del.type='button';del.setAttribute('aria-label','Жауап нұсқасын алып тастау');row.append(choice,valueInput,del);options.append(row);return row;
    }
    data.options.forEach((value,i)=>option(value,data.correct===i));MathEdAnswerControls({container:options,add:more,rows:()=>[...options.children],max:5,removeSelector:'button',addRow:()=>option(),removeRow:row=>row.remove(),change:update});builder.append(card);renumber();return card;
  }
  if(builder) {
    JSON.parse(document.getElementById('hw-initial-quiz').textContent).forEach(question);
    add.addEventListener('click',()=>{const card=question(); if(card)card.querySelector('textarea').focus();});
    document.getElementById('hw-create').addEventListener('submit',()=>{
      const quiz=[...builder.children].map(card=>({text:card.querySelector('textarea').value,options:[...card.querySelectorAll('input[type=text]')].map(x=>x.value),correct:Number(card.querySelector('input[type=radio]:checked').value)}));
      document.getElementById('hw-quiz-data').value=JSON.stringify(quiz);
    });
  }
  let urls=[];
  document.querySelectorAll('[data-file-label]').forEach(input=>input.addEventListener('change',()=>{
    const files=[...input.files], isPhoto=input.name==='photos', limit=isPhoto?5:3, size=(isPhoto?5:10)*1024*1024;
    let message=files.length>limit?`Ең көбі ${limit} файл таңдаңыз.`:files.some(f=>f.size>size)?`Әр файл ${isPhoto?5:10} МБ-тан аспауы керек.`:'';
    const extensions=isPhoto?/\.(png|jpe?g)$/i:/\.(pdf|docx?)$/i;
    if(files.some(f=>!extensions.test(f.name)))message=isPhoto?'PNG немесе JPG суретін таңдаңыз.':'PDF немесе Word құжатын таңдаңыз.';
    input.setCustomValidity(message);
    document.getElementById(input.dataset.fileLabel).textContent=message||files.map(f=>f.name).join(' · ')||'Файл таңдалмады';
    if(isPhoto){const preview=document.getElementById('hw-previews');preview.replaceChildren();urls.forEach(URL.revokeObjectURL);urls=[];if(!message)files.forEach(file=>{const url=URL.createObjectURL(file);urls.push(url);const figure=make('figure','hw-preview-item'),img=make('img','hw-preview');img.src=url;img.alt='Жіберілетін жұмыстың алдын ала көрінісі';figure.append(img,make('figcaption','',file.name));preview.append(figure);});}
  }));
  document.querySelectorAll('.hw-form').forEach(form=>form.addEventListener('submit',()=>{
    const button=form.querySelector('button[type=submit]');if(button){button.disabled=true;button.dataset.original=button.textContent;button.textContent='Сақталуда…';}
  }));
  window.addEventListener('pageshow',()=>document.querySelectorAll('[data-original]').forEach(b=>{b.disabled=false;b.textContent=b.dataset.original;}));
  const viewer=document.getElementById('hw-viewer'), img=document.getElementById('hw-full-image');
  let zoom=1,baseWidth=600;
  function scale(){img.style.width=`${baseWidth*zoom}px`;document.getElementById('hw-zoom-label').textContent=`${Math.round(zoom*100)}%`;}
  if(viewer){
    document.querySelectorAll('[data-photo]').forEach(button=>button.addEventListener('click',()=>{
      zoom=1;img.onload=()=>{baseWidth=Math.min(img.naturalWidth,viewer.clientWidth-40);scale();};img.src=button.dataset.photo;viewer.showModal();document.body.classList.add('hw-locked-scroll');
    }));
    document.getElementById('hw-close').addEventListener('click',()=>viewer.close());
    viewer.addEventListener('close',()=>document.body.classList.remove('hw-locked-scroll'));
    viewer.querySelectorAll('[data-zoom]').forEach(button=>button.addEventListener('click',()=>{zoom=button.dataset.zoom==='reset'?1:Math.max(.5,Math.min(4,zoom+(button.dataset.zoom==='in'?.25:-.25)));scale();}));
  }
})();

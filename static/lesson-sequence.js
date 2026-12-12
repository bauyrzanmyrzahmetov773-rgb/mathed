(() => {
  const sequence = document.getElementById('lesson-sequence');
  if (!sequence) return;
  const button = document.getElementById('lesson-test-link');
  let hint = document.getElementById('lesson-test-hint'), busy = false;
  function message(text) {
    if (!hint) {
      hint = document.createElement('p');
      hint.id = 'lesson-test-hint';
      hint.setAttribute('role', 'status');
      sequence.append(hint);
    }
    hint.hidden = false;
    hint.textContent = text;
  }
  async function finished() {
    if (busy) return;
    busy = true;
    try {
      const response = await fetch(`/api/lesson/${sequence.dataset.lesson}/video-finished`, {
        method: 'POST', headers: {'X-CSRF-Token': document.querySelector('meta[name="csrf-token"]').content}
      });
      if (!response.ok) throw new Error('save');
      if (button) { button.hidden = false; button.style.removeProperty('display'); }
      message(button ? 'Видео аяқталды. Енді тест тапсыруға болады.' : 'Бейнесабақ аяқталды.');
    } catch (error) {
      busy = false;
      message('Нәтиже сақталмады. Қайталап көріңіз.');
      const retry = document.createElement('button');
      retry.type = 'button'; retry.textContent = 'Қайта сақтау';
      retry.className = 'button secondary small'; retry.onclick = finished;
      hint.append(retry);
    }
  }
  const video = document.querySelector('.player video');
  if (video) { window.MathEdResume?.native(video); video.addEventListener('ended', finished); return; }
  const frame = document.querySelector('.player iframe');
  if (!frame || !frame.src.startsWith('https://www.youtube-nocookie.com/embed/')) return;
  frame.referrerPolicy = 'strict-origin-when-cross-origin';
  const url = new URL(frame.src);
  url.searchParams.set('enablejsapi', '1');
  url.searchParams.set('origin', location.origin);
  url.searchParams.set('playsinline', '1');
  url.searchParams.set('rel', '0');
  if (frame.src !== url.toString()) frame.src = url.toString();
  frame.id = 'lesson-youtube-player';
  let initialized = false;
  function startPlayer() {
    if (initialized) return;
    initialized = true;
    new YT.Player(frame.id, {events: {
      onReady(event) { window.MathEdResume?.youtube(event.target); },
      onStateChange(event) { window.MathEdResume?.state(event.data); if (event.data === YT.PlayerState.ENDED) finished(); },
      onError(event) {
        const errors = {
          2: 'Бейне сілтемесі дұрыс емес. Кураторға хабарласыңыз.',
          100: 'Бейне өшірілген немесе жабық. Кураторға хабарласыңыз.',
          101: 'Бейне авторы сайт ішінде көрсетуге рұқсат бермеген. Кураторға хабарласыңыз.',
          150: 'Бейне авторы сайт ішінде көрсетуге рұқсат бермеген. Кураторға хабарласыңыз.',
          153: 'YouTube сайтты растай алмады. Бетті жаңартып көріңіз немесе кураторға хабарласыңыз.'
        };
        message(errors[event.data] || 'Бейне жүктелмеді. Интернет байланысын тексеріп, бетті жаңартыңыз.');
      }
    }});
  }
  if (window.YT && window.YT.Player) { startPlayer(); return; }
  const previousReady = window.onYouTubeIframeAPIReady;
  window.onYouTubeIframeAPIReady = () => {
    if (typeof previousReady === 'function') previousReady();
    startPlayer();
  };
  const script = document.createElement('script');
  script.src = 'https://www.youtube.com/iframe_api';
  script.onerror = () => message('YouTube қызметіне қосылу мүмкін болмады. Байланысты тексеріп, бетті жаңартыңыз.');
  document.head.append(script);
})();

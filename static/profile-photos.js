(() => {
  const input = document.getElementById('profile-photo');
  const preview = document.getElementById('profile-preview');
  const status = document.getElementById('photo-status');
  if (!input || !preview) return;
  const original = preview.innerHTML;
  let objectUrl;
  input.addEventListener('change', () => {
    if (objectUrl) URL.revokeObjectURL(objectUrl);
    preview.innerHTML = original;
    const file = input.files[0];
    status.textContent = '';
    input.setCustomValidity('');
    if (!file) return;
    if (file.size > 5 * 1024 * 1024 || !/\.(jpe?g|png|webp)$/i.test(file.name)) {
      status.textContent = 'JPG, PNG немесе WebP суретін таңдаңыз. Ең үлкен көлемі — 5 МБ.';
      input.value = '';
      return;
    }
    objectUrl = URL.createObjectURL(file);
    const image = new Image();
    image.alt = 'Таңдалған профиль суреті';
    image.onload = () => {
      if (image.src !== objectUrl) return;
      preview.replaceChildren(image);
      status.textContent = 'Сурет таңдалды. Қолдану үшін «Суретті сақтау» батырмасын басыңыз.';
    };
    image.onerror = () => { input.value = ''; status.textContent = 'Бұл сурет ашылмады. Басқа файл таңдаңыз.'; };
    image.src = objectUrl;
  });
})();

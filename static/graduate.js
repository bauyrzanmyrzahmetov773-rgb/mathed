(() => {
  const params = new URLSearchParams(location.search);
  document.querySelectorAll('[data-graduate-fields]').forEach(fields => {
    const form = fields.closest('form'), grade = form?.querySelector('[name="category"]');
    if (!grade) return;
    const subject = fields.querySelector('[name="graduate_subject"]');
    if (params.get('category') === 'magistratura' && !location.pathname.endsWith('/edit')) grade.value = 'magistratura';
    function update() {
      const enabled = grade.value === 'magistratura';
      fields.hidden = !enabled;
      fields.querySelectorAll('select').forEach(select => {select.disabled = !enabled; select.required = enabled;});
      form.querySelectorAll('[data-graduate-subject]').forEach(row => {
        const mismatch = enabled && row.dataset.graduateSubject !== subject.value;
        if (row.tagName === 'OPTION') {row.hidden = row.disabled = mismatch || row.dataset.category !== grade.value; if (row.disabled && row.selected) row.parentElement.value = '';}
        else {row.hidden = mismatch || row.dataset.grade !== grade.value; const input = row.querySelector('input'); if (input) {input.disabled = row.hidden; if (input.disabled) input.checked = false;}}
      });
    }
    grade.addEventListener('change', update); subject.addEventListener('change', update); update();
  });
})();

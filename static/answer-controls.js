/* Shared answer-count controls. Each editor keeps its own payload and selection model. */
window.MathEdAnswerControls = function ({container, add, rows, addRow, removeRow, change, max = 8, min = 2, removeSelector = '.answer-corner-remove'}) {
  function refresh() {
    const current = rows();
    current.forEach(row => { row.querySelector(removeSelector).disabled = current.length <= min; });
    add.disabled = current.length >= max;
    if (change) change(current);
  }
  container.addEventListener('click', event => {
    const button = event.target.closest(removeSelector);
    if (!button || !container.contains(button)) return;
    const current = rows();
    const row = current.find(item => item.contains(button));
    if (!row || current.length <= min) return;
    removeRow(row);
    refresh();
  });
  add.addEventListener('click', () => {
    if (rows().length >= max) return;
    const row = addRow();
    refresh();
    row?.querySelector('input[type=text]')?.focus();
  });
  refresh();
  return {refresh};
};

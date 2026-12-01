function fitTextPage(area) {
  const block = area.querySelector('.inscription');
  let size = parseFloat(getComputedStyle(block).getPropertyValue('--ideal')) || 70;
  block.style.fontSize = size + 'px';
  const words = block.querySelector('.sheet-text, .sheet-title');
  const style = getComputedStyle(words);
  const context = document.createElement('canvas').getContext('2d');
  context.font = style.fontSize + ' ' + style.fontFamily;
  const tracking = parseFloat(style.letterSpacing) || 0;
  const longest = Math.max(...words.innerText.split('\n').map(line =>
    context.measureText(line).width + tracking * Math.max(0, line.length - 1)));
  // Preserve an author's line break when a modest size change will keep it intact.
  const ratio = words.clientWidth / Math.max(1, longest);
  if (ratio < 1 && ratio >= .75) {
    size = Math.max(40, Math.floor(size * ratio) - 1);
    block.style.fontSize = size + 'px';
  }
  while (block.offsetHeight > area.clientHeight && size > 40) {
    size -= 2;
    block.style.fontSize = size + 'px';
  }
  area.toggleAttribute('data-overflow', block.offsetHeight > area.clientHeight);
}
function fitTextPages() {
  document.querySelectorAll('.text-area').forEach(fitTextPage);
}
(window.__NOTE_FONTS_READY__ || document.fonts.ready).then(fitTextPages);
document.addEventListener('input', event => {
  const area = event.target.closest('.text-area');
  if (area) fitTextPage(area);
});

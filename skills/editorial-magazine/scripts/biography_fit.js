// Evaluated by the exporter after fonts and images settle. Only the two offsets
// are written to the editable document; it does not need JavaScript to render.
() => {
  const errors = [];
  const pages = [];
  const tolerance = 1;

  function lineRects(root) {
    const rects = [];
    if (!root) return rects;
    const nodes = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const range = document.createRange();
    while (nodes.nextNode()) {
      if (!nodes.currentNode.textContent.trim()) continue;
      range.selectNodeContents(nodes.currentNode);
      rects.push(...Array.from(range.getClientRects()).filter(r => r.width && r.height));
    }
    return rects;
  }

  // Include the painted background of the topic label, which extends beyond
  // the text range. Check against actual portrait alpha in display coordinates.
  function portraitMask(image) {
    const box = image.getBoundingClientRect();
    const scale = Math.min(box.width / image.naturalWidth, box.height / image.naturalHeight);
    const w = image.naturalWidth * scale, h = image.naturalHeight * scale;
    const [x, y] = getComputedStyle(image).objectPosition.split(' ').map(v => parseFloat(v) / 100);
    const canvas = document.createElement('canvas');
    canvas.width = Math.ceil(box.width);
    canvas.height = Math.ceil(box.height);
    const ctx = canvas.getContext('2d', {willReadFrequently: true});
    ctx.drawImage(image, (box.width - w) * x, (box.height - h) * y, w, h);
    const pixels = ctx.getImageData(0, 0, canvas.width, canvas.height).data;
    const rows = [];
    let top = canvas.height, bottom = 0;
    for (let row = 0; row < canvas.height; row++) {
      let first = canvas.width, last = -1;
      for (let col = 0; col < canvas.width; col++) {
        if (pixels[4 * (row * canvas.width + col) + 3] <= 32) continue;
        first = Math.min(first, col);
        last = col;
      }
      rows.push([first, last]);
      if (last >= first) {
        top = Math.min(top, row);
        bottom = row + 1;
      }
    }
    if (bottom <= top) throw Error('中央抠图没有可见人物。');
    return {
      center: box.top + (top + bottom) / 2,
      touches(rect) {
        const l = Math.max(0, Math.floor(rect.left - box.left));
        const r = Math.min(canvas.width, Math.ceil(rect.right - box.left));
        if (r <= l) return false;
        const t = Math.max(0, Math.floor(rect.top - box.top));
        const b = Math.min(rows.length, Math.ceil(rect.bottom - box.top));
        for (let y = t; y < b; y++) {
          const [first, last] = rows[y];
          if (first < r && last >= l) return true;
        }
        return false;
      }
    };
  }

  function fitSide(side, property, label, portrait, caption, body, bottomLimit) {
    const sections = Array.from(side.querySelectorAll(':scope > section'));
    if (!sections.length) throw Error(label + '缺少正文。');
    const bounds = side.getBoundingClientRect();
    const top = Math.max(body.getBoundingClientRect().top, bounds.top);
    const setOffset = n => body.style.setProperty(property, n + 'px');
    sections[0].style.marginTop = 'var(' + property + ')';
    let best, nearestFailure;
    function measure(offset) {
      setOffset(offset);
      const rects = sections.flatMap(lineRects);
      rects.push(...Array.from(side.querySelectorAll('.ribbon span')).flatMap(s => Array.from(s.getClientRects())));
      if (!rects.length) throw Error(label + '没有可见文字。');
      const first = Math.min(...rects.map(r => r.top)), last = Math.max(...rects.map(r => r.bottom));
      const distance = (first + last) / 2 - portrait.center;
      const outside = rects.some(r => r.left < bounds.left - tolerance || r.right > bounds.right + tolerance);
      const overflow = Math.max(0, top - first, last - bottomLimit);
      let reason = '';
      if (outside) reason = '有文字超出栏宽';
      else if (overflow > tolerance) reason = '文字超出可用高度 ' + Math.ceil(overflow) + 'px';
      else if (rects.some(r => portrait.touches(r))) reason = '文字或标题压住了人物轮廓';
      else if (rects.some(r => caption.some(c => overlaps(r, c)))) reason = '与中央肖像图注重叠';
      if (!reason && (!best || Math.abs(distance) < Math.abs(best.distance))) best = {offset, distance};
      if (reason && (!nearestFailure || overflow < nearestFailure.overflow)) nearestFailure = {reason, overflow};
      return distance;
    }
    // Line breaks can jump at a change in shoulder width. Keep the closest
    // valid measured candidate, even if a later bisection step hits that jump.
    let low = 0, high = Math.max(0, Math.floor(bottomLimit - top));
    measure(0);
    for (let i = 0; i < 10 && low <= high; i++) {
      const mid = Math.floor((low + high) / 2);
      if (measure(mid) >= 0) high = mid - 1;
      else low = mid + 1;
    }
    if (!best) {
      setOffset(0);
      throw Error(label + nearestFailure.reason + '；请调整该栏文案。');
    }
    setOffset(best.offset);
    return {offset: best.offset, centerDelta: Math.round(best.distance)};
  }

  function overlaps(a, b) {
    return a.left < b.right - tolerance && a.right > b.left + tolerance &&
      a.top < b.bottom - tolerance && a.bottom > b.top + tolerance;
  }

  for (const [i, article] of Array.from(document.querySelectorAll('[data-page]')).entries()) {
    if (!article.matches('[data-template="biography"][data-bio-bound="1"]')) continue;
    const prefix = '第 ' + (i + 1) + ' 张人物全景页：';
    const body = article.querySelector('.bio-body');
    const hero = body?.querySelector('.portrait img');
    const works = article.querySelector('.works');
    const footer = article.querySelector('footer');
    const header = article.querySelector('.bio-header');
    if (!hero?.naturalWidth || !works || !footer || !header) {
      errors.push(prefix + '中央肖像、标题、作品栏或页脚缺失。');
      continue;
    }
    const portrait = portraitMask(hero);
    const caption = lineRects(hero.closest('figure').querySelector('figcaption'));
    const worksLabel = works.querySelector(':scope > h2');
    const bottom = Math.min(body.getBoundingClientRect().bottom, works.getBoundingClientRect().top,
      worksLabel?.getBoundingClientRect().top ?? Infinity);
    const early = header.querySelector('.early-portrait');
    const earlyInk = lineRects(early);
    if (early?.querySelector('img')) earlyInk.push(early.querySelector('img').getBoundingClientRect());
    for (const node of header.querySelectorAll('h1,.intro,.identity')) {
      if (lineRects(node).some(r => earlyInk.some(b => overlaps(r,b)) || r.bottom > body.getBoundingClientRect().top + tolerance))
        errors.push(prefix + '页首的姓名、身份或导语过长，请调整页首文案。');
    }
    if (earlyInk.some(r => r.bottom > body.getBoundingClientRect().top + tolerance))
      errors.push(prefix + '左上辅图的图注超出页首，请精简图注。');
    const fit = {page: i + 1};
    for (const [key, property, label] of [
      ['chronology', '--bio-left-copy-offset', '左栏（生平阶段）'],
      ['topics', '--bio-right-copy-offset', '右栏（主题）']
    ]) {
      const side = body.querySelector('.' + key);
      try {
        if (!side) throw Error(label + '缺失。');
        fit[key] = fitSide(side, property, label, portrait, caption, body, bottom);
      } catch (error) {
        errors.push(prefix + error.message);
      }
    }
    const footerTop = footer.getBoundingClientRect().top;
    // The section title intentionally straddles the top rule. Font ascenders
    // can overlap the date line's font box even when the ink remains separate.
    // A second title line, however, would cover the first row of entries.
    const headingLines = new Set(lineRects(worksLabel).map(r => Math.round(r.top)));
    if (headingLines.size > 1) errors.push(prefix + '底栏标题须排在一行，请精简标题。');
    for (const slot of works.querySelectorAll(':scope > .work,:scope > figure')) {
      const box = slot.getBoundingClientRect();
      if (lineRects(slot).some(r => r.left < box.left - tolerance ||
          r.right > box.right + tolerance || r.bottom > footerTop + tolerance))
        errors.push(prefix + '底栏条目或辅图图注过长，请精简该条目。');
    }
    pages.push(fit);
  }
  return {pages, errors: [...new Set(errors)]};
}

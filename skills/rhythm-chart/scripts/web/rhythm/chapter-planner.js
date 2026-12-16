// Pre-render 3-step chapter & choreography planner with drag-and-drop interactions.
import {CAM_LABELS, TRACK_PALETTE, clamp, fmtShort as fmtSec} from './shared.js';

const DEFAULT_CAMERA_IDS = ['flashback', 'macro', 'quest', 'follow', 'close', 'climb', 'breakout', 'pullback', 'ranking'];
const DEFAULT_CAMERAS = DEFAULT_CAMERA_IDS.map(id => [id, CAM_LABELS[id]]);

const CAMERA_DESCS = {
  flashback: '开局约10秒高潮爆燃预演，随后极速倒带回撤至历史起点',
  macro: '大跨度全局视野，纵览长周期时代浪潮',
  quest: '锁定前高基准，展现漫长收复与攻顶拉锯',
  follow: '紧贴实时 K 线，聚焦波段博弈与逆势抗压',
  close: '贴身超近距镜头，放大急跌震荡与密集连击',
  climb: '稳步抬升视角，呈现趋势蓄力与拾级而上',
  breakout: '冲刺拉升运镜，强化破顶爆发与高潮主升浪',
  pullback: '拉远视野对比峰谷回撤与结构纵深',
  ranking: '三层阶梯滚动榜单落幕，定格榜首冠军',
};

const DRAG_MIME = 'application/x-rhythm-drag';

function fmtYM(dateStr) {
  if (!dateStr) return '';
  return String(dateStr).slice(0, 7).replace('-', '.');
}

function fmtDate(dateStr) {
  return dateStr ? String(dateStr).slice(0, 10) : '';
}

export function createChapterPlanner({
  onChange,
  getMusicMode,
  setMusicMode,
  getMusicCatalogue,
  getMarketValue,
  getUploadFiles,
  onPreviewSection,
  getPreviewState,
}) {
  const countBar = document.getElementById('chapter-count-bar');
  const countButtons = [...(countBar?.querySelectorAll('[data-chapter-count]') ?? [])];
  const resetBtn = document.getElementById('chapter-reset-btn');
  const splitStage = document.getElementById('chapter-split-stage');
  const splitCanvas = document.getElementById('chapter-split-canvas');
  const splitHandlesEl = document.getElementById('chapter-split-handles');
  const splitHintEl = document.getElementById('chapter-split-hint');
  const cardsEl = document.getElementById('chapter-cards');
  const techPoolEl = document.getElementById('technique-pool');
  const techAutoBtn = document.getElementById('technique-auto-btn');
  const musicAutoBtn = document.getElementById('music-auto-mood-btn');
  const musicSingleBtn = document.getElementById('music-single-btn');
  const addFlashbackBtn = document.getElementById('add-flashback-intro-btn');
  const addRankingBtn = document.getElementById('add-ranking-outro-btn');

  let cameraEntries = DEFAULT_CAMERAS.slice();
  let state = {
    ready: false,
    loading: false,
    error: '',
    market: 'ndx',
    title: '',
    observations: 0,
    iStart: 0,
    recommendedCount: 6,
    maxCount: 6,
    countMode: 'auto',
    count: 6,
    boundaries: [],
    customBoundaries: false,
    sparkline: null,
    rankingSummary: null,
    chapters: [],
    activeChapterIdx: 0,
  };

  let fetchController = null;
  let activeDrag = null;
  let activeTouchDrag = null;
  let dragGhostEl = null;
  let draggingHandleIdx = -1;
  let trackColorMap = new Map();

  function refreshTrackColors() {
    trackColorMap = new Map();
    let ci = 0;
    for (const ch of state.chapters) {
      const key = (getMusicMode() === 'library' && ch.track) ? ch.track : `ch-${ch.index}`;
      if (!trackColorMap.has(key)) {
        trackColorMap.set(key, TRACK_PALETTE[ci++ % TRACK_PALETTE.length]);
      }
    }
  }

  function colorForChapter(ch) {
    const key = (getMusicMode() === 'library' && ch.track) ? ch.track : `ch-${ch.index}`;
    return trackColorMap.get(key) || TRACK_PALETTE[ch.index % TRACK_PALETTE.length];
  }

  function cameraLabel(cam) {
    const found = cameraEntries.find(([k]) => k === cam);
    return found ? found[1] : (CAM_LABELS[cam] || cam || '近景追击');
  }

  function trackName(tid) {
    const cat = getMusicCatalogue();
    return cat[tid]?.name || tid || '未指定';
  }

  function trackSections(tid) {
    const cat = getMusicCatalogue();
    const secs = cat[tid]?.sections;
    return Array.isArray(secs) ? secs : [];
  }

  const HYPE_OUTRO_TRACKS = ['mortals', 'royalty', 'heroes-tonight', 'invincible', 'symbolism'];

  function pickRankingSection(secs) {
    if (!secs.length) return null;
    const crown = secs.find(x => x.crown);
    if (crown) return crown;
    const climaxes = secs.filter(x => x.mood === 'climax');
    if (climaxes.length) {
      return [...climaxes].sort((a, b) => (b.energy || 0) - (a.energy || 0))[0];
    }
    return secs[secs.length - 1];
  }

  function defaultOutroTrackAndSection() {
    const cat = getMusicCatalogue();
    for (const id of HYPE_OUTRO_TRACKS) {
      if (cat[id]) {
        const secs = trackSections(id);
        return {track: id, section: pickRankingSection(secs)};
      }
    }
    const anyOutro = Object.entries(cat).find(([, e]) => e?.category === 'outro');
    if (anyOutro) {
      const secs = trackSections(anyOutro[0]);
      return {track: anyOutro[0], section: pickRankingSection(secs)};
    }
    return {track: null, section: null};
  }

  function defaultAuditionRange(ch, idx) {
    if (ch.sectionFrom != null && ch.sectionTo != null && ch.sectionTo > ch.sectionFrom) {
      return {from: ch.sectionFrom, to: ch.sectionTo, sectionId: ch.sectionId || null};
    }
    const secs = trackSections(ch.track);
    if (!secs.length) return {from: null, to: null, sectionId: null};
    let pick = secs[0];
    if (ch.camera === 'ranking') {
      pick = pickRankingSection(secs) || secs[secs.length - 1];
    } else if (idx === state.chapters.length - 1) {
      pick = secs[secs.length - 1];
    } else if (idx > 0) {
      pick = secs[Math.min(secs.length - 1, idx % secs.length)];
    }
    return {from: pick.from, to: pick.to, sectionId: pick.id};
  }

  function clearChapterSection(ch) {
    ch.sectionId = '';
    ch.sectionFrom = null;
    ch.sectionTo = null;
    ch.sectionLabel = '';
  }

  function applyChapterSection(ch, sec) {
    if (!sec) {
      clearChapterSection(ch);
      return;
    }
    ch.sectionId = sec.id || '';
    ch.sectionFrom = Number(sec.from);
    ch.sectionTo = Number(sec.to);
    ch.sectionLabel = sec.label || '';
  }

  function defaultFlashbackTrack() {
    const cat = getMusicCatalogue();
    for (const id of ['xenogenesis', 'passo-funk', 'barrete', 'fearless-funk']) {
      if (cat[id]) return id;
    }
    const rec = Object.entries(cat).find(([, e]) => e?.recommended && e?.category !== 'outro');
    return rec ? rec[0] : (Object.keys(cat)[0] || null);
  }

  function isSpecialCamera(cam) {
    return cam === 'ranking' || cam === 'flashback';
  }

  function hasLeadFlashback() {
    return state.chapters.length > 0 && state.chapters[0].camera === 'flashback';
  }

  function hasTailRanking() {
    return state.chapters.length > 0 && state.chapters[state.chapters.length - 1].camera === 'ranking';
  }

  function sparklineLayout(w = 100) {
    const nChase = state.chapters.filter(c => !isSpecialCamera(c.camera)).length;
    const leadFb = hasLeadFlashback() && nChase > 0;
    const tailRk = hasTailRanking() && nChase > 0;
    const leftFrac = leadFb ? 0.18 : 0.0;
    const rightFrac = tailRk ? 0.18 : 0.0;
    const chaseFrac = nChase > 0 ? Math.max(0.2, 1.0 - leftFrac - rightFrac) : 0.0;
    const leftW = Math.round(w * leftFrac);
    const rightW = Math.round(w * rightFrac);
    const chaseX0 = leftW;
    const chaseW = nChase > 0 ? Math.max(0, w - leftW - rightW) : 0;
    return {leadFb, tailRk, leftFrac, chaseFrac, rightFrac, leftW, chaseX0, chaseW, rightW, nChase};
  }

  function dateAtBar(barIdx) {
    const sp = state.sparkline;
    if (!sp || !sp.indices?.length) return '';
    const idxs = sp.indices;
    let lo = 0, hi = idxs.length - 1;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (idxs[mid] < barIdx) lo = mid + 1;
      else hi = mid;
    }
    if (lo > 0 && Math.abs(idxs[lo - 1] - barIdx) < Math.abs(idxs[lo] - barIdx)) return sp.dates[lo - 1];
    return sp.dates[lo] || '';
  }

  function setCameras(cameraDict) {
    if (cameraDict && typeof cameraDict === 'object' && Object.keys(cameraDict).length) {
      cameraEntries = Object.entries(cameraDict);
    }
    renderTechniquePool();
    renderChapterCards();
  }

  function notifyChange() {
    refreshTrackColors();
    onChange?.();
  }

  function renderCountBar() {
    for (const btn of countButtons) {
      const n = Number(btn.dataset.chapterCount);
      const disabled = state.observations > 0 && n > state.maxCount;
      const active = n === state.count;
      const isRec = n === state.recommendedCount;
      btn.disabled = disabled;
      btn.setAttribute('aria-pressed', String(active));
      btn.classList.toggle('is-recommended', isRec);
      btn.title = disabled
        ? `当前数据最多划分 ${state.maxCount} 章`
        : isRec ? `${n} 章（智能推荐）` : `划分为 ${n} 章`;
    }
    if (resetBtn) {
      const isCustomized = state.countMode === 'manual' || state.customBoundaries;
      resetBtn.classList.toggle('is-active', isCustomized);
    }
  }

  function drawSplitBar() {
    if (!splitCanvas) return;
    const rect = splitCanvas.getBoundingClientRect();
    const w = Math.floor(rect.width);
    const h = Math.floor(rect.height || 44);
    if (!w || !h) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    if (splitCanvas.width !== Math.ceil(w * dpr) || splitCanvas.height !== Math.ceil(h * dpr)) {
      splitCanvas.width = Math.ceil(w * dpr);
      splitCanvas.height = Math.ceil(h * dpr);
    }
    const ctx = splitCanvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);

    ctx.fillStyle = '#101417';
    ctx.fillRect(0, 0, w, h);

    const n = Math.max(2, state.observations);
    const maxI = Math.max(1, n - 1);
    const lay = sparklineLayout(w);
    const {leadFb, tailRk, leftW, chaseX0, chaseW, rightW} = lay;
    const xOf = barI => chaseX0 + clamp(barI / maxI, 0, 1) * chaseW;

    // 1a. Leading Flashback Intro crimson/cyan block
    if (leadFb && leftW >= 20) {
      const grad = ctx.createLinearGradient(0, 0, leftW, 0);
      grad.addColorStop(0, 'rgba(255, 107, 87, 0.34)');
      grad.addColorStop(1, 'rgba(56, 189, 248, 0.22)');
      ctx.fillStyle = grad;
      ctx.globalAlpha = state.activeChapterIdx === 0 ? 1.0 : 0.78;
      ctx.fillRect(0, 0, leftW, h);
      ctx.fillStyle = '#ff6b57';
      ctx.globalAlpha = 0.92;
      ctx.fillRect(0, h - 3, leftW, 3);
      ctx.globalAlpha = 1;
      if (chaseW > 0) {
        ctx.fillStyle = 'rgba(103, 232, 249, 0.72)';
        ctx.fillRect(leftW - 1.5, 0, 1.5, h);
      }
      ctx.fillStyle = '#ffc7bc';
      ctx.font = '700 9.5px "PingFang SC", system-ui, sans-serif';
      ctx.textBaseline = 'middle';
      ctx.textAlign = 'center';
      ctx.fillText(leftW >= 48 ? '闪回开局' : '⚡闪回', leftW / 2, h / 2);
      ctx.textAlign = 'left';
    }

    // 1b. Chronological chase chapter color segments
    refreshTrackColors();
    const chaseChs = state.chapters.filter(c => !isSpecialCamera(c.camera));
    let chaseIdx = 0;
    for (let idx = 0; idx < state.chapters.length; idx++) {
      const ch = state.chapters[idx];
      if (isSpecialCamera(ch.camera)) continue;
      const x0 = chaseIdx === 0 ? chaseX0 : xOf(ch.i0);
      const x1 = chaseIdx === chaseChs.length - 1 ? (chaseX0 + chaseW) : xOf(ch.i1);
      chaseIdx++;
      const pal = colorForChapter(ch);
      const segW = Math.max(1, x1 - x0);
      ctx.fillStyle = pal.border;
      ctx.globalAlpha = idx === state.activeChapterIdx ? 0.24 : 0.14;
      ctx.fillRect(x0, 0, segW, h);
      ctx.globalAlpha = 0.85;
      ctx.fillRect(x0, h - 3, segW, 3);
      ctx.globalAlpha = 1;
      if (segW >= 24) {
        ctx.fillStyle = pal.text;
        ctx.globalAlpha = 0.88;
        ctx.font = '700 9.5px "PingFang SC", system-ui, sans-serif';
        ctx.textBaseline = 'top';
        ctx.fillText(`第${idx + 1}章`, x0 + 5, 4);
        ctx.globalAlpha = 1;
      }
    }

    // 1c. Tail Ranking Outro gold block
    if (tailRk && rightW >= 20) {
      const rkX0 = chaseX0 + chaseW;
      const rkW = w - rkX0;
      const lastIdx = state.chapters.length - 1;
      ctx.fillStyle = '#f6c96c';
      ctx.globalAlpha = lastIdx === state.activeChapterIdx ? 0.28 : 0.16;
      ctx.fillRect(rkX0, 0, rkW, h);
      ctx.globalAlpha = 0.92;
      ctx.fillRect(rkX0, h - 3, rkW, 3);
      ctx.globalAlpha = 1;
      if (chaseW > 0) {
        ctx.fillStyle = 'rgba(246, 201, 108, 0.72)';
        ctx.fillRect(rkX0, 0, 1.5, h);
      }
      ctx.fillStyle = '#ffe1a1';
      ctx.font = '700 9.5px "PingFang SC", system-ui, sans-serif';
      ctx.textBaseline = 'middle';
      ctx.textAlign = 'center';
      ctx.fillText(rkW >= 48 ? '榜单落幕' : '榜单', rkX0 + rkW / 2, h / 2);
      ctx.textAlign = 'left';
    }

    // 2. Price sparkline curve
    const sp = state.sparkline;
    if (sp && sp.indices?.length >= 2 && chaseW >= 16) {
      const padTop = 14, padBot = 7;
      const plotH = Math.max(8, h - padTop - padBot);
      ctx.beginPath();
      for (let k = 0; k < sp.indices.length; k++) {
        const px = xOf(sp.indices[k]);
        const py = padTop + (1 - sp.values[k]) * plotH;
        if (k === 0) ctx.moveTo(px, py);
        else ctx.lineTo(px, py);
      }
      ctx.strokeStyle = 'rgba(232, 241, 245, 0.78)';
      ctx.lineWidth = 1.4;
      ctx.lineJoin = 'round';
      ctx.stroke();

      // Subtle structural turn snap hints on the curve
      for (const turn of sp.turns || []) {
        const tx = xOf(turn.i);
        ctx.fillStyle = 'rgba(255, 201, 74, 0.48)';
        ctx.beginPath();
        ctx.arc(tx, h - 6, 2, 0, Math.PI * 2);
        ctx.fill();
      }
    }

    // 3. Dashed chapter boundary seams (only between chronological K-line chase chapters)
    for (let j = 1; j < state.boundaries.length - 1; j++) {
      if (isSpecialCamera(state.chapters[j - 1]?.camera) || isSpecialCamera(state.chapters[j]?.camera)) continue;
      if (state.boundaries[j] <= state.iStart || state.boundaries[j] >= maxI) continue;
      const sx = xOf(state.boundaries[j]);
      ctx.save();
      ctx.strokeStyle = draggingHandleIdx === j ? '#fff4b8' : '#ffc94a';
      ctx.lineWidth = draggingHandleIdx === j ? 1.8 : 1.2;
      ctx.setLineDash([3, 2]);
      ctx.beginPath();
      ctx.moveTo(sx, 0);
      ctx.lineTo(sx, h);
      ctx.stroke();
      ctx.restore();
    }
  }

  function syncSplitHint(customText = null) {
    if (!splitHintEl) return;
    if (customText) {
      splitHintEl.hidden = false;
      splitHintEl.textContent = customText;
      splitHintEl.classList.add('is-live');
      return;
    }
    splitHintEl.classList.remove('is-live');
    if (state.error) {
      splitHintEl.hidden = false;
      splitHintEl.textContent = state.error;
      return;
    }
    splitHintEl.hidden = true;
    splitHintEl.textContent = '';
  }

  function renderSplitHandles() {
    if (!splitHandlesEl) return;
    const maxI = Math.max(1, state.observations - 1);
    const interiorCount = Math.max(0, state.boundaries.length - 2);
    if (interiorCount <= 0) {
      splitHandlesEl.replaceChildren();
      return;
    }
    const {leftFrac, chaseFrac} = sparklineLayout(100);
    const pctOf = barI => clamp((leftFrac + clamp(barI / maxI, 0, 1) * chaseFrac) * 100, leftFrac * 100 + 1, (leftFrac + chaseFrac) * 100 - 1);
    const nodes = [];
    for (let j = 1; j < state.boundaries.length - 1; j++) {
      if (isSpecialCamera(state.chapters[j - 1]?.camera) || isSpecialCamera(state.chapters[j]?.camera)) continue;
      const splitI = state.boundaries[j];
      if (splitI <= state.iStart || splitI >= maxI) continue;
      const pct = pctOf(splitI);
      const handle = document.createElement('button');
      handle.type = 'button';
      handle.className = 'split-handle' + (draggingHandleIdx === j ? ' is-dragging' : '');
      handle.dataset.splitIndex = String(j);
      handle.draggable = false;
      handle.style.left = `${pct.toFixed(2)}%`;
      const cutDate = fmtDate(state.chapters[j - 1]?.toDate || dateAtBar(splitI));
      handle.title = `拖动调整第 ${j} / ${j + 1} 章分界（${cutDate}），左右方向键微调`;
      handle.setAttribute('aria-label', `第 ${j} 章与第 ${j + 1} 章分界点 ${cutDate}`);
      handle.innerHTML = '<span class="split-diamond" aria-hidden="true"></span>';

      handle.addEventListener('pointerdown', event => {
        if (!event.isPrimary || event.button !== 0 || state.observations < 20) return;
        event.preventDefault();
        event.stopPropagation();
        handle.setPointerCapture?.(event.pointerId);
        draggingHandleIdx = j;
        handle.classList.add('is-dragging');
        const trackRect = splitHandlesEl.getBoundingClientRect();
        const leftPx = trackRect.width * leftFrac;
        const effWidth = Math.max(1, trackRect.width * chaseFrac);
        const minGap = Math.max(8, Math.min(20, Math.floor(state.observations / (state.count * 4))));
        const prevBound = (j === 1 || isSpecialCamera(state.chapters[j - 2]?.camera))
          ? state.iStart
          : state.boundaries[j - 1];
        const lo = prevBound + minGap;
        const nextBound = (j === state.boundaries.length - 2 || isSpecialCamera(state.chapters[j + 1]?.camera))
          ? state.observations - 1
          : state.boundaries[j + 1];
        const hi = nextBound - minGap;

        let dragPaintRaf = 0;
        let pendingHintText = '';
        const flushDragPaint = () => {
          dragPaintRaf = 0;
          drawSplitBar();
          if (pendingHintText) syncSplitHint(pendingHintText);
          updateCardDatesLive(j - 1);
          updateCardDatesLive(j);
        };

        const applyClientX = (clientX, freeMove = false) => {
          const frac = clamp((clientX - (trackRect.left + leftPx)) / effWidth, 0, 1);
          let nextI = clamp(Math.round(frac * maxI), lo, hi);
          let snappedTurn = null;
          if (!freeMove && state.sparkline?.turns?.length) {
            const snapBarTol = Math.max(2, Math.round((8 / effWidth) * maxI));
            let bestDist = snapBarTol + 1;
            for (const t of state.sparkline.turns) {
              if (t.i < lo || t.i > hi) continue;
              const dist = Math.abs(t.i - nextI);
              if (dist <= snapBarTol && dist < bestDist) {
                bestDist = dist;
                snappedTurn = t;
              }
            }
            if (snappedTurn) nextI = snappedTurn.i;
          }
          if (nextI === state.boundaries[j]) return;
          state.boundaries[j] = nextI;
          state.customBoundaries = true;
          const nextDate = snappedTurn?.date || dateAtBar(nextI);
          if (state.chapters[j - 1]) {
            state.chapters[j - 1].i1 = nextI;
            state.chapters[j - 1].toDate = nextDate;
          }
          if (state.chapters[j]) {
            state.chapters[j].i0 = nextI;
            state.chapters[j].fromDate = nextDate;
          }
          handle.style.left = `${pctOf(nextI).toFixed(2)}%`;
          pendingHintText = `◆ 第${j}/${j + 1}章分界：${fmtDate(nextDate)}${snappedTurn ? ` · ${snappedTurn.label}` : ''}`;
          if (!dragPaintRaf) dragPaintRaf = requestAnimationFrame(flushDragPaint);
        };

        const onMove = moveEv => applyClientX(moveEv.clientX, moveEv.altKey || moveEv.shiftKey);
        const onEnd = () => {
          if (dragPaintRaf) {
            cancelAnimationFrame(dragPaintRaf);
            dragPaintRaf = 0;
          }
          handle.removeEventListener('pointermove', onMove);
          handle.removeEventListener('pointerup', onEnd);
          handle.removeEventListener('pointercancel', onEnd);
          draggingHandleIdx = -1;
          handle.classList.remove('is-dragging');
          drawSplitBar();
          updateCardDatesLive(j - 1);
          updateCardDatesLive(j);
          renderCountBar();
          syncSplitHint();
          notifyChange();
          fetchPreview({keepCustomBoundaries: true});
        };
        handle.addEventListener('pointermove', onMove);
        handle.addEventListener('pointerup', onEnd);
        handle.addEventListener('pointercancel', onEnd);
      });

      handle.addEventListener('keydown', event => {
        if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return;
        event.preventDefault();
        const step = Math.max(1, Math.round(state.observations * (event.shiftKey ? 0.05 : 0.015)));
        const delta = event.key === 'ArrowLeft' ? -step : step;
        const minGap = Math.max(8, Math.min(20, Math.floor(state.observations / (state.count * 4))));
        const prevBound = (j === 1 || isSpecialCamera(state.chapters[j - 2]?.camera))
          ? state.iStart
          : state.boundaries[j - 1];
        const nextBound = (j === state.boundaries.length - 2 || isSpecialCamera(state.chapters[j + 1]?.camera))
          ? state.observations - 1
          : state.boundaries[j + 1];
        const lo = prevBound + minGap;
        const hi = nextBound - minGap;
        const nextI = clamp(state.boundaries[j] + delta, lo, hi);
        if (nextI === state.boundaries[j]) return;
        state.boundaries[j] = nextI;
        state.customBoundaries = true;
        const nextDate = dateAtBar(nextI);
        if (state.chapters[j - 1]) { state.chapters[j - 1].i1 = nextI; state.chapters[j - 1].toDate = nextDate; }
        if (state.chapters[j]) { state.chapters[j].i0 = nextI; state.chapters[j].fromDate = nextDate; }
        renderSplitHandles();
        drawSplitBar();
        renderCountBar();
        syncSplitHint();
        updateCardDatesLive(j - 1);
        updateCardDatesLive(j);
        notifyChange();
        fetchPreview({keepCustomBoundaries: true});
      });

      nodes.push(handle);
    }
    splitHandlesEl.replaceChildren(...nodes);
  }

  function updateCardDatesLive(idx) {
    const ch = state.chapters[idx];
    if (!ch || !cardsEl) return;
    const card = cardsEl.querySelector(`.chapter-card[data-chapter-index="${idx}"]`);
    const dateEl = card?.querySelector('.ch-dates');
    if (dateEl) dateEl.textContent = `${fmtYM(ch.fromDate)}—${fmtYM(ch.toDate)}`;
  }

  let lastHighlightCard = null;
  let lastHighlightKind = '';

  function clearDropHighlights() {
    lastHighlightCard = null;
    lastHighlightKind = '';
    if (!cardsEl) return;
    for (const el of cardsEl.querySelectorAll('.is-drop-target,.is-slot-target')) {
      el.classList.remove('is-drop-target', 'is-slot-target');
    }
  }

  function flashSlot(chapterIdx, slotClass) {
    requestAnimationFrame(() => {
      const card = cardsEl?.querySelector(`.chapter-card[data-chapter-index="${chapterIdx}"]`);
      const target = slotClass ? card?.querySelector(slotClass) : card;
      if (!target) return;
      target.classList.remove('just-dropped');
      void target.offsetWidth;
      target.classList.add('just-dropped');
    });
  }

  function swapChapterSections(a, b) {
    const tmp = [a.sectionId, a.sectionFrom, a.sectionTo, a.sectionLabel];
    a.sectionId = b.sectionId;
    a.sectionFrom = b.sectionFrom;
    a.sectionTo = b.sectionTo;
    a.sectionLabel = b.sectionLabel;
    [b.sectionId, b.sectionFrom, b.sectionTo, b.sectionLabel] = tmp;
  }

  function applyDrop(payload, toIndex) {
    if (!payload || toIndex < 0 || toIndex >= state.chapters.length) return false;
    const dst = state.chapters[toIndex];
    state.activeChapterIdx = toIndex;
    if (payload.kind === 'camera' && payload.camera) {
      const wasSpecial = isSpecialCamera(dst.camera);
      const isSpecial = isSpecialCamera(payload.camera);
      const changedSpecial = wasSpecial !== isSpecial || (wasSpecial && dst.camera !== payload.camera);
      dst.camera = payload.camera;
      dst.cameraLocked = true;
      if (payload.camera === 'ranking' && !dst.trackLocked && getMusicMode() === 'library') {
        const def = defaultOutroTrackAndSection();
        if (def.track) {
          dst.track = def.track;
          applyChapterSection(dst, def.section);
        }
      } else if (payload.camera === 'flashback' && !dst.trackLocked && getMusicMode() === 'library') {
        const defTrack = defaultFlashbackTrack();
        if (defTrack) {
          dst.track = defTrack;
          clearChapterSection(dst);
        }
      }
      renderAll();
      flashSlot(toIndex, '.ch-slot-camera');
      notifyChange();
      if (changedSpecial) {
        fetchPreview({resetAll: false, keepCustomBoundaries: false, sendCameras: true});
      }
      return true;
    }
    if (payload.kind === 'music-section' && payload.track) {
      if (getMusicMode() !== 'library') setMusicMode('library');
      dst.track = payload.track;
      dst.trackLocked = true;
      applyChapterSection(dst, {
        id: payload.sectionId,
        from: payload.from,
        to: payload.to,
        label: payload.label,
      });
      renderAll();
      flashSlot(toIndex, '.ch-sec-row');
      notifyChange();
      return true;
    }
    if (payload.kind === 'music' && payload.track) {
      if (getMusicMode() !== 'library') setMusicMode('library');
      if (dst.track !== payload.track) clearChapterSection(dst);
      dst.track = payload.track;
      dst.trackLocked = true;
      renderAll();
      flashSlot(toIndex, '.ch-slot-music');
      notifyChange();
      return true;
    }
    const fromIdx = Number(payload.fromIndex);
    if (!Number.isInteger(fromIdx) || fromIdx === toIndex || fromIdx < 0 || fromIdx >= state.chapters.length) {
      return false;
    }
    const src = state.chapters[fromIdx];
    if (payload.kind === 'chapter-camera') {
      const specialChanged = isSpecialCamera(dst.camera) !== isSpecialCamera(src.camera) || (isSpecialCamera(dst.camera) && dst.camera !== src.camera);
      const tmp = dst.camera;
      dst.camera = src.camera;
      src.camera = tmp;
      dst.cameraLocked = true;
      src.cameraLocked = true;
      renderAll();
      flashSlot(toIndex, '.ch-slot-camera');
      flashSlot(fromIdx, '.ch-slot-camera');
      notifyChange();
      if (specialChanged) fetchPreview({resetAll: false, keepCustomBoundaries: false, sendCameras: true});
      return true;
    }
    if (payload.kind === 'chapter-music') {
      if (getMusicMode() !== 'library') return false;
      const tmp = dst.track;
      dst.track = src.track;
      src.track = tmp;
      swapChapterSections(dst, src);
      dst.trackLocked = true;
      src.trackLocked = true;
      renderAll();
      flashSlot(toIndex, '.ch-slot-music');
      flashSlot(fromIdx, '.ch-slot-music');
      notifyChange();
      return true;
    }
    if (payload.kind === 'chapter-pair') {
      const specialChanged = isSpecialCamera(dst.camera) !== isSpecialCamera(src.camera) || (isSpecialCamera(dst.camera) && dst.camera !== src.camera);
      const tmpCam = dst.camera;
      dst.camera = src.camera;
      src.camera = tmpCam;
      dst.cameraLocked = true;
      src.cameraLocked = true;
      if (getMusicMode() === 'library') {
        const tmpTrack = dst.track;
        dst.track = src.track;
        src.track = tmpTrack;
        swapChapterSections(dst, src);
        dst.trackLocked = true;
        src.trackLocked = true;
      }
      renderAll();
      flashSlot(toIndex, null);
      flashSlot(fromIdx, null);
      notifyChange();
      if (specialChanged) fetchPreview({resetAll: false, keepCustomBoundaries: false, sendCameras: true});
      return true;
    }
    return false;
  }

  function highlightDropCard(card, payload) {
    const kind = payload?.kind || '';
    if (card === lastHighlightCard && kind === lastHighlightKind) return;
    clearDropHighlights();
    if (!card || !payload) return;
    const idx = Number(card.dataset.chapterIndex);
    if (payload.fromIndex === idx) return;
    lastHighlightCard = card;
    lastHighlightKind = kind;
    card.classList.add('is-drop-target');
    if (payload.kind === 'camera' || payload.kind === 'chapter-camera') {
      card.querySelector('.ch-slot-camera')?.classList.add('is-slot-target');
    } else if (payload.kind === 'music' || payload.kind === 'chapter-music' || payload.kind === 'music-section') {
      card.querySelector('.ch-slot-music')?.classList.add('is-slot-target');
      if (payload.kind === 'music-section') {
        card.querySelector('.ch-sec-row')?.classList.add('is-slot-target');
      }
    } else if (payload.kind === 'chapter-pair') {
      card.querySelector('.ch-slot-camera')?.classList.add('is-slot-target');
      card.querySelector('.ch-slot-music')?.classList.add('is-slot-target');
    }
  }

  function ensureDragGhost(label) {
    if (!dragGhostEl) {
      dragGhostEl = document.createElement('div');
      dragGhostEl.className = 'drag-ghost';
      document.body.append(dragGhostEl);
    }
    dragGhostEl.textContent = label;
    dragGhostEl.hidden = false;
    return dragGhostEl;
  }

  function hideDragGhost() {
    if (dragGhostEl) dragGhostEl.hidden = true;
  }

  function wireDraggable(el, getPayload, ghostLabel) {
    el.draggable = true;
    el.addEventListener('dragstart', event => {
      if (event.target instanceof Element && event.target.closest('select,button.music-preview-btn,button.music-sec-toggle,button.music-sec-play,button.ch-sec-preview-btn')) {
        event.preventDefault();
        return;
      }
      const payload = getPayload();
      if (!payload) {
        event.preventDefault();
        return;
      }
      event.stopPropagation();
      activeDrag = payload;
      el.classList.add('is-dragging');
      const serialized = JSON.stringify(payload);
      event.dataTransfer.effectAllowed = payload.fromIndex != null ? 'move' : 'copy';
      try {
        event.dataTransfer.setData(DRAG_MIME, serialized);
        event.dataTransfer.setData('text/plain', serialized);
      } catch {
        // Ignore browser-specific DataTransfer quirks; activeDrag holds payload.
      }
    });
    el.addEventListener('dragend', () => {
      activeDrag = null;
      el.classList.remove('is-dragging');
      clearDropHighlights();
    });

    // Touch drag fallback (never interferes with desktop mouse dragstart)
    el.addEventListener('touchstart', event => {
      if (event.touches.length !== 1) return;
      if (event.target instanceof Element && event.target.closest('select,button.music-preview-btn,button.music-sec-toggle,button.music-sec-play,button.ch-sec-preview-btn')) return;
      const t = event.touches[0];
      activeTouchDrag = {
        el,
        payload: getPayload(),
        label: typeof ghostLabel === 'function' ? ghostLabel() : ghostLabel,
        startX: t.clientX,
        startY: t.clientY,
        moved: false,
      };
    }, {passive: true});

    el.addEventListener('touchmove', event => {
      if (!activeTouchDrag || activeTouchDrag.el !== el || event.touches.length !== 1) return;
      const t = event.touches[0];
      const dx = t.clientX - activeTouchDrag.startX;
      const dy = t.clientY - activeTouchDrag.startY;
      if (!activeTouchDrag.moved && Math.hypot(dx, dy) < 10) return;
      activeTouchDrag.moved = true;
      event.preventDefault();
      const ghost = ensureDragGhost(activeTouchDrag.label);
      ghost.style.transform = `translate3d(${t.clientX + 10}px, ${t.clientY - 18}px, 0)`;
      el.classList.add('is-dragging');
      const over = document.elementFromPoint(t.clientX, t.clientY)?.closest('.chapter-card');
      highlightDropCard(over, activeTouchDrag.payload);
    }, {passive: false});

    el.addEventListener('touchend', event => {
      if (!activeTouchDrag || activeTouchDrag.el !== el) return;
      const drag = activeTouchDrag;
      activeTouchDrag = null;
      el.classList.remove('is-dragging');
      hideDragGhost();
      clearDropHighlights();
      if (!drag.moved) return;
      const t = event.changedTouches[0];
      const over = document.elementFromPoint(t.clientX, t.clientY)?.closest('.chapter-card');
      if (over) applyDrop(drag.payload, Number(over.dataset.chapterIndex));
    });
  }

  function renderTechniquePool() {
    if (!techPoolEl) return;
    const usedCams = new Set(state.chapters.map(c => c.camera));
    techPoolEl.replaceChildren(...cameraEntries.map(([key, label]) => {
      const chip = document.createElement('div');
      chip.className = 'tech-chip' + (usedCams.has(key) ? ' is-used' : '');
      chip.setAttribute('role', 'listitem');
      chip.tabIndex = 0;
      chip.dataset.camera = key;
      chip.title = `${label}：${CAMERA_DESCS[key] || '章节运镜手法'}（拖到章节卡片，或点击应用到当前选中章节）`;
      chip.innerHTML = `<span class="drag-grip" aria-hidden="true">⠿</span><span>${label}</span>`;
      wireDraggable(chip, () => ({kind: 'camera', camera: key}), `手法 · ${label}`);
      const applyToActive = () => {
        if (!state.chapters.length) return;
        const idx = clamp(state.activeChapterIdx, 0, state.chapters.length - 1);
        applyDrop({kind: 'camera', camera: key}, idx);
      };
      chip.addEventListener('click', applyToActive);
      chip.addEventListener('keydown', event => {
        if (event.key === 'Enter' || event.key === ' ') {
          event.preventDefault();
          applyToActive();
        }
      });
      return chip;
    }));
  }

  function renderChapterCards() {
    if (!cardsEl) return;
    if (!state.chapters.length) {
      cardsEl.innerHTML = `<p class="muted chapter-empty">${state.error || (state.loading ? '正在划分章节…' : '选择行情数据后自动生成章节')}</p>`;
      return;
    }
    refreshTrackColors();
    const mode = getMusicMode();
    const catalogue = getMusicCatalogue();
    const trackEntries = Object.entries(catalogue)
      .sort(([, a], [, b]) => Boolean(b.recommended) - Boolean(a.recommended));
    const trackOptionsFrag = document.createDocumentFragment();
    for (const [tid, entry] of trackEntries) {
      trackOptionsFrag.append(new Option(entry.name, tid));
    }

    cardsEl.replaceChildren(...state.chapters.map((ch, idx) => {
      const isRanking = ch.camera === 'ranking';
      const isFlashback = ch.camera === 'flashback';
      const pal = isRanking
        ? {border: '#f6c96c', fill: 'rgba(246, 201, 108, 0.14)', text: '#ffe1a1'}
        : (isFlashback
          ? {border: '#ff6b57', fill: 'rgba(255, 107, 87, 0.14)', text: '#ffb8ab'}
          : colorForChapter(ch));
      const card = document.createElement('div');
      card.className = 'chapter-card'
        + (idx === state.activeChapterIdx ? ' is-active' : '')
        + (isRanking ? ' is-ranking' : '')
        + (isFlashback ? ' is-flashback' : '');
      card.dataset.chapterIndex = String(idx);
      card.style.setProperty('--ch-accent', pal.border);
      card.style.setProperty('--ch-tint', pal.fill);

      // Header row: swap grip + chapter number + title + date span
      const head = document.createElement('div');
      head.className = 'ch-head';
      const grip = document.createElement('span');
      grip.className = 'ch-drag-handle drag-grip';
      grip.textContent = '⠿';
      grip.title = '拖动到其他章节，互换手法与音乐配置';
      wireDraggable(grip, () => ({kind: 'chapter-pair', fromIndex: idx}), `第${idx + 1}章配置`);

      const num = document.createElement('span');
      num.className = 'ch-num';
      num.textContent = `第${idx + 1}章`;

      const title = document.createElement('span');
      title.className = 'ch-title';
      title.textContent = ch.title || `第 ${idx + 1} 章`;
      title.title = ch.title || '';

      const dates = document.createElement('span');
      dates.className = 'ch-dates mono';
      dates.textContent = isRanking
        ? (state.rankingSummary?.count ? `TOP ${state.rankingSummary.count}` : '')
        : (isFlashback ? '片头闪回' : `${fmtYM(ch.fromDate)}—${fmtYM(ch.toDate)}`);

      head.append(grip, num, title, ...(dates.textContent ? [dates] : []));

      // Slots row: Technique slot + Music slot
      const slots = document.createElement('div');
      slots.className = 'ch-slots';

      // Camera / Technique slot
      const camSlot = document.createElement('div');
      camSlot.className = 'ch-slot ch-slot-camera';
      camSlot.title = `第${idx + 1}章手法：${cameraLabel(ch.camera)}（拖动左侧标签可章间互换，或下拉切换）`;
      const camPayload = () => ({kind: 'chapter-camera', fromIndex: idx, camera: ch.camera});
      wireDraggable(camSlot, camPayload, `手法 · ${cameraLabel(ch.camera)}`);
      const camTag = document.createElement('span');
      camTag.className = 'ch-slot-tag ch-slot-grip';
      camTag.textContent = '⠿';
      camTag.title = '拖动到其他章节互换手法';
      wireDraggable(camTag, camPayload, `手法 · ${cameraLabel(ch.camera)}`);
      const camSelect = document.createElement('select');
      camSelect.className = 'ch-slot-select ch-camera-select';
      camSelect.draggable = false;
      camSelect.setAttribute('aria-label', `第${idx + 1}章手法`);
      for (const [key, label] of cameraEntries) {
        camSelect.append(new Option(label, key, false, key === ch.camera));
      }
      camSelect.addEventListener('change', event => {
        event.stopPropagation();
        const prevCam = ch.camera;
        const nextCam = camSelect.value;
        const specialChanged = isSpecialCamera(prevCam) !== isSpecialCamera(nextCam) || (isSpecialCamera(prevCam) && prevCam !== nextCam);
        ch.camera = nextCam;
        ch.cameraLocked = true;
        if (nextCam === 'ranking' && !ch.trackLocked && getMusicMode() === 'library') {
          const def = defaultOutroTrackAndSection();
          if (def.track) {
            ch.track = def.track;
            applyChapterSection(ch, def.section);
          }
        } else if (nextCam === 'flashback' && !ch.trackLocked && getMusicMode() === 'library') {
          const defTrack = defaultFlashbackTrack();
          if (defTrack) {
            ch.track = defTrack;
            clearChapterSection(ch);
          }
        }
        state.activeChapterIdx = idx;
        renderAll();
        notifyChange();
        if (specialChanged) {
          fetchPreview({resetAll: false, keepCustomBoundaries: false, sendCameras: true});
        }
      });
      camSlot.append(camTag, camSelect);

      // Music slot
      const musicSlot = document.createElement('div');
      musicSlot.className = 'ch-slot ch-slot-music';
      const musicTag = document.createElement('span');
      musicTag.className = 'ch-slot-tag' + (mode === 'library' ? ' ch-slot-grip' : '');
      musicTag.textContent = mode === 'library' ? '⠿ ♪' : '♪';

      if (mode === 'library') {
        musicSlot.title = `第${idx + 1}章音乐：${trackName(ch.track)}（拖动左侧标签可章间互换，或下拉切换）`;
        const musicPayload = () => ({kind: 'chapter-music', fromIndex: idx, track: ch.track});
        wireDraggable(musicSlot, musicPayload, `♪ ${trackName(ch.track)}`);
        musicTag.title = '拖动到其他章节互换音乐';
        wireDraggable(musicTag, musicPayload, `♪ ${trackName(ch.track)}`);
        const musicSelect = document.createElement('select');
        musicSelect.className = 'ch-slot-select ch-music-select';
        musicSelect.draggable = false;
        musicSelect.setAttribute('aria-label', `第${idx + 1}章音乐`);
        musicSelect.append(trackOptionsFrag.cloneNode(true));
        if (ch.track && !catalogue[ch.track]) {
          musicSelect.append(new Option(ch.track, ch.track));
        }
        if (ch.track) musicSelect.value = ch.track;
        musicSelect.addEventListener('change', event => {
          event.stopPropagation();
          if (ch.track !== musicSelect.value) clearChapterSection(ch);
          ch.track = musicSelect.value;
          ch.trackLocked = true;
          state.activeChapterIdx = idx;
          renderAll();
          notifyChange();
          const range = defaultAuditionRange(ch, idx);
          onPreviewSection?.(ch.track, {...range, chapterIndex: idx}, {restart: true});
        });
        musicSlot.append(musicTag, musicSelect);
      } else if (mode === 'upload') {
        const upLabel = document.createElement('span');
        upLabel.className = 'ch-slot-static';
        upLabel.textContent = state.count > 1 ? `上传曲目 · 智能切段 #${idx + 1}` : '上传曲目 · 完整配乐';
        musicSlot.append(musicTag, upLabel);
      } else {
        const silentLabel = document.createElement('span');
        silentLabel.className = 'ch-slot-static muted';
        silentLabel.textContent = '无配乐（拖曲库可启用）';
        musicSlot.append(musicTag, silentLabel);
      }

      slots.append(camSlot, musicSlot);
      card.append(head, slots);

      // 3rd row: Musical section selector + inline audition button (when in library mode)
      if (mode === 'library' && ch.track) {
        const secs = trackSections(ch.track);
        const secRow = document.createElement('div');
        secRow.className = 'ch-sec-row';

        const secSelect = document.createElement('select');
        secSelect.className = 'ch-slot-select ch-section-select';
        secSelect.draggable = false;
        secSelect.setAttribute('aria-label', `第${idx + 1}章音乐段落`);
        secSelect.append(new Option('智能选段', '', false, !ch.sectionId));
        for (const s of secs) {
          const text = `段${s.index} · ${s.label} (${fmtSec(s.from)}–${fmtSec(s.to)})`;
          secSelect.append(new Option(text, s.id, false, s.id === ch.sectionId));
        }
        secSelect.addEventListener('change', event => {
          event.stopPropagation();
          const chosen = secs.find(s => s.id === secSelect.value) || null;
          applyChapterSection(ch, chosen);
          ch.trackLocked = true;
          state.activeChapterIdx = idx;
          notifyChange();
          renderChapterCards();
          const range = defaultAuditionRange(ch, idx);
          onPreviewSection?.(ch.track, {...range, chapterIndex: idx}, {restart: true});
        });

        const curPrev = getPreviewState?.();
        const isPlayingThis = Boolean(curPrev && curPrev.chapterIndex === idx && curPrev.trackId === ch.track);
        const playBtn = document.createElement('button');
        playBtn.type = 'button';
        playBtn.draggable = false;
        playBtn.className = 'ch-sec-preview-btn' + (isPlayingThis ? ' is-playing' : '');
        playBtn.dataset.chapterIndex = String(idx);
        playBtn.setAttribute('aria-pressed', String(isPlayingThis));
        playBtn.textContent = isPlayingThis ? '■ 停止' : '▶ 试听';
        playBtn.title = isPlayingThis ? '停止试听本章节音乐段' : '试听本章节当前所选音乐段落';
        playBtn.addEventListener('click', event => {
          event.stopPropagation();
          const range = defaultAuditionRange(ch, idx);
          onPreviewSection?.(ch.track, {...range, chapterIndex: idx});
        });

        secRow.append(secSelect, playBtn);
        card.append(secRow);
      }

      card.addEventListener('click', event => {
        if (event.target instanceof Element && event.target.closest('select,button')) return;
        if (state.activeChapterIdx !== idx) {
          state.activeChapterIdx = idx;
          for (const el of cardsEl.children) {
            el.classList.toggle('is-active', Number(el.dataset.chapterIndex) === idx);
          }
          drawSplitBar();
        }
      });

      // Drop target handlers (forgiving whole-card target!)
      card.addEventListener('dragenter', event => {
        event.preventDefault();
        highlightDropCard(card, activeDrag);
      });
      card.addEventListener('dragover', event => {
        event.preventDefault();
        event.dataTransfer.dropEffect = activeDrag?.fromIndex != null ? 'move' : 'copy';
        highlightDropCard(card, activeDrag);
      });
      card.addEventListener('dragleave', event => {
        if (event.relatedTarget instanceof Node && card.contains(event.relatedTarget)) return;
        card.classList.remove('is-drop-target');
        card.querySelector('.ch-slot-camera')?.classList.remove('is-slot-target');
        card.querySelector('.ch-slot-music')?.classList.remove('is-slot-target');
      });
      card.addEventListener('drop', event => {
        event.preventDefault();
        event.stopPropagation();
        clearDropHighlights();
        let payload = activeDrag;
        if (!payload) {
          const raw = event.dataTransfer.getData(DRAG_MIME) || event.dataTransfer.getData('text/plain');
          if (raw) {
            try { payload = JSON.parse(raw); } catch { payload = null; }
          }
        }
        activeDrag = null;
        if (payload) applyDrop(payload, idx);
      });

      return card;
    }));
  }

  function renderAll() {
    renderCountBar();
    renderSplitHandles();
    drawSplitBar();
    syncSplitHint();
    renderChapterCards();
    renderTechniquePool();
  }

  function mergePreviewResponse(data, {preserveLocks = false} = {}) {
    const prevByIdx = state.chapters;
    state.ready = true;
    state.loading = false;
    state.error = '';
    state.market = data.market ?? state.market;
    state.title = data.title ?? '';
    state.observations = Number(data.observations || 0);
    state.iStart = Number(data.iStart || 0);
    state.recommendedCount = Number(data.recommendedCount || 1);
    state.maxCount = Number(data.maxCount || 1);
    state.count = Number(data.count || 1);
    state.boundaries = Array.isArray(data.boundaries) ? data.boundaries.map(Number) : [];
    state.sparkline = data.sparkline || null;
    state.rankingSummary = data.rankingSummary || null;

    const catalogue = getMusicCatalogue();
    const validTrackIds = new Set(Object.keys(catalogue));
    const fallbackTrack = Object.keys(catalogue)[0] || null;

    state.chapters = (data.chapters || []).map((ch, idx) => {
      const prev = preserveLocks ? prevByIdx[idx] : null;
      const keepCam = Boolean(prev?.cameraLocked && prev.camera);
      const keepTrack = Boolean(prev?.trackLocked && prev.track && validTrackIds.has(prev.track));
      const resolvedTrack = keepTrack ? prev.track : (ch.track && validTrackIds.has(ch.track) ? ch.track : fallbackTrack);
      const keepSec = Boolean(keepTrack && prev?.sectionId && prev.sectionFrom != null && prev.sectionTo != null);
      const hasRespSec = Boolean(!keepTrack && ch.sectionId && ch.srcFrom != null && ch.srcTo != null);
      return {
        index: idx,
        id: ch.id || `ch-${idx + 1}`,
        i0: Number(ch.i0),
        i1: Number(ch.i1),
        fromDate: ch.fromDate,
        toDate: ch.toDate,
        title: ch.title,
        shortTitle: ch.shortTitle,
        role: ch.role || 'rise',
        autoCamera: ch.camera,
        camera: keepCam ? prev.camera : ch.camera,
        cameraLocked: keepCam,
        autoTrack: ch.track || fallbackTrack,
        track: resolvedTrack,
        trackLocked: keepTrack,
        sectionId: keepSec ? prev.sectionId : (hasRespSec ? ch.sectionId : ''),
        sectionFrom: keepSec ? prev.sectionFrom : (hasRespSec ? Number(ch.srcFrom) : null),
        sectionTo: keepSec ? prev.sectionTo : (hasRespSec ? Number(ch.srcTo) : null),
        sectionLabel: keepSec ? (prev.sectionLabel || '') : '',
      };
    });
    state.activeChapterIdx = clamp(state.activeChapterIdx, 0, Math.max(0, state.chapters.length - 1));
    if (addFlashbackBtn) {
      const alreadyFb = hasLeadFlashback();
      addFlashbackBtn.classList.toggle('is-active', alreadyFb);
      addFlashbackBtn.textContent = alreadyFb ? '⚡ 闪回开局' : '+ 闪回开局';
    }
    if (addRankingBtn) {
      const alreadyHas = hasTailRanking();
      addRankingBtn.classList.toggle('is-active', alreadyHas);
      addRankingBtn.textContent = alreadyHas ? '★ 排名落幕' : '+ 排名落幕';
    }
    renderAll();
    notifyChange();
  }

  async function fetchPreview({
    resetAll = false,
    keepCustomBoundaries = false,
    overrideTrackAssign = null,
    sendCameras = false,
    overrideCameras = null,
    preserveLocks = null,
    forceAutoCameras = false,
  } = {}) {
    const marketVal = getMarketValue();
    if (fetchController) fetchController.abort();
    fetchController = new AbortController();
    const {signal} = fetchController;

    if (resetAll) {
      state.countMode = 'auto';
      state.customBoundaries = false;
      state.activeChapterIdx = 0;
    }

    const shouldPreserve = preserveLocks != null ? Boolean(preserveLocks) : !resetAll;
    let activeCams = null;
    if (!resetAll && !forceAutoCameras) {
      if (Array.isArray(overrideCameras)) {
        activeCams = overrideCameras;
      } else if (sendCameras || state.countMode === 'manual' || state.chapters.some(c => c.cameraLocked || isSpecialCamera(c.camera))) {
        activeCams = state.chapters
          .slice(0, state.count)
          .map(c => (c.cameraLocked || isSpecialCamera(c.camera)) ? c.camera : 'auto');
      }
    }

    if (marketVal === 'upload') {
      const {quotes, evidence} = getUploadFiles();
      if (!quotes) {
        state.ready = false;
        state.loading = false;
        state.error = '';
        state.chapters = [];
        state.boundaries = [];
        state.sparkline = null;
        state.rankingSummary = null;
        state.observations = 0;
        renderAll();
        notifyChange();
        return;
      }
      state.loading = true;
      state.error = '';
      syncSplitHint();
      try {
        const fd = new FormData();
        fd.set('market', 'upload');
        fd.set('quotes', quotes);
        if (evidence) fd.set('evidence', evidence);
        fd.set('count', state.countMode === 'manual' ? String(state.count) : 'auto');
        if (keepCustomBoundaries && state.customBoundaries && state.boundaries.length === state.count + 1) {
          fd.set('boundaries', JSON.stringify(state.boundaries));
        }
        if (activeCams?.length) fd.set('cameras', JSON.stringify(activeCams));
        if (overrideTrackAssign) fd.set('track_assign', overrideTrackAssign);
        const resp = await fetch('/api/chapters/preview', {method: 'POST', body: fd, signal});
        const data = await resp.json();
        if (!resp.ok) throw new Error(data.error || '无法解析上传的行情 CSV。');
        mergePreviewResponse(data, {preserveLocks: shouldPreserve});
      } catch (err) {
        if (err.name === 'AbortError') return;
        state.loading = false;
        state.error = err.message || '无法预览章节划分。';
        renderAll();
      }
      return;
    }

    state.loading = true;
    state.error = '';
    syncSplitHint();
    try {
      const params = new URLSearchParams();
      params.set('market', marketVal);
      params.set('count', state.countMode === 'manual' ? String(state.count) : 'auto');
      if (keepCustomBoundaries && state.customBoundaries && state.boundaries.length === state.count + 1) {
        params.set('boundaries', state.boundaries.join(','));
      }
      if (activeCams?.length) params.set('cameras', activeCams.join(','));
      if (overrideTrackAssign) params.set('track_assign', overrideTrackAssign);
      const resp = await fetch(`/api/chapters/preview?${params.toString()}`, {signal});
      const data = await resp.json();
      if (!resp.ok) throw new Error(data.error || '无法加载章节划分。');
      mergePreviewResponse(data, {preserveLocks: shouldPreserve});
    } catch (err) {
      if (err.name === 'AbortError') return;
      state.loading = false;
      state.error = err.message || '无法加载章节划分。';
      renderAll();
    }
  }

  // Bind Step 2 count buttons (preserving current lead flashback / tail ranking bookend toggles cleanly)
  for (const btn of countButtons) {
    btn.addEventListener('click', () => {
      const next = Number(btn.dataset.chapterCount);
      if (btn.disabled) return;
      if (next === state.count && state.countMode === 'manual') return;
      const leadFb = hasLeadFlashback();
      const tailRk = hasTailRanking();
      let nextCams;
      if (next === 1) {
        nextCams = ['auto'];
      } else if (next === 2) {
        nextCams = leadFb ? ['flashback', 'auto'] : (tailRk ? ['auto', 'ranking'] : ['auto', 'auto']);
      } else {
        nextCams = [
          leadFb ? 'flashback' : 'auto',
          ...Array(next - 2).fill('auto'),
          tailRk ? 'ranking' : 'auto',
        ];
      }
      state.countMode = 'manual';
      state.count = next;
      state.customBoundaries = false;
      renderCountBar();
      fetchPreview({
        resetAll: false,
        keepCustomBoundaries: false,
        overrideCameras: nextCams,
        preserveLocks: false,
      });
    });
  }

  resetBtn?.addEventListener('click', () => {
    fetchPreview({resetAll: true});
  });

  techAutoBtn?.addEventListener('click', () => {
    for (const ch of state.chapters) {
      ch.cameraLocked = false;
    }
    fetchPreview({
      resetAll: false,
      keepCustomBoundaries: state.customBoundaries,
      forceAutoCameras: true,
      preserveLocks: false,
    });
  });

  musicAutoBtn?.addEventListener('click', () => {
    if (getMusicMode() !== 'library') setMusicMode('library');
    for (const ch of state.chapters) {
      ch.track = ch.autoTrack || ch.track;
      ch.trackLocked = false;
      clearChapterSection(ch);
    }
    renderAll();
    notifyChange();
  });

  musicSingleBtn?.addEventListener('click', () => {
    if (getMusicMode() !== 'library') setMusicMode('library');
    const active = state.chapters[state.activeChapterIdx] || state.chapters[0];
    const targetTrack = active?.track || Object.keys(getMusicCatalogue())[0];
    if (!targetTrack) return;
    for (const ch of state.chapters) {
      ch.track = targetTrack;
      ch.trackLocked = true;
      clearChapterSection(ch);
    }
    renderAll();
    notifyChange();
  });

  addFlashbackBtn?.addEventListener('click', () => {
    if (!state.chapters.length) return;
    // Bidirectional toggle: clicking when already active removes the leading flashback chapter.
    if (state.chapters[0].camera === 'flashback') {
      state.countMode = 'manual';
      state.customBoundaries = false;
      if (state.chapters.length > 1) {
        state.chapters.shift();
        state.chapters.forEach((c, i) => {
          c.index = i;
          c.id = `ch-${i + 1}`;
        });
        state.count = state.chapters.length;
      } else {
        state.chapters[0].camera = 'follow';
        state.chapters[0].cameraLocked = false;
      }
      state.activeChapterIdx = 0;
      renderAll();
      notifyChange();
      fetchPreview({resetAll: false, keepCustomBoundaries: false, sendCameras: true});
      return;
    }
    const defTrack = defaultFlashbackTrack();
    if (state.count < state.maxCount) {
      state.countMode = 'manual';
      state.count += 1;
      state.customBoundaries = false;
      const firstDate = state.chapters[0]?.fromDate || '';
      const newCh = {
        index: 0,
        id: 'ch-1',
        i0: state.iStart,
        i1: state.iStart,
        fromDate: firstDate,
        toDate: firstDate,
        title: `${state.title || '数据'} · 爆燃开局`,
        shortTitle: '爆燃倒叙',
        role: 'flashback',
        autoCamera: 'flashback',
        camera: 'flashback',
        cameraLocked: true,
        autoTrack: defTrack || state.chapters[0]?.track || null,
        track: defTrack || state.chapters[0]?.track || null,
        trackLocked: Boolean(defTrack),
        sectionId: '',
        sectionFrom: null,
        sectionTo: null,
        sectionLabel: '',
      };
      state.chapters.unshift(newCh);
      state.chapters.forEach((c, i) => {
        c.index = i;
        c.id = `ch-${i + 1}`;
      });
      state.activeChapterIdx = 0;
    } else {
      const head = state.chapters[0];
      head.camera = 'flashback';
      head.cameraLocked = true;
      if (defTrack && !head.trackLocked && getMusicMode() === 'library') {
        head.track = defTrack;
        head.trackLocked = true;
        clearChapterSection(head);
      }
      state.activeChapterIdx = 0;
    }
    renderAll();
    notifyChange();
    fetchPreview({resetAll: false, keepCustomBoundaries: false, sendCameras: true});
  });

  addRankingBtn?.addEventListener('click', () => {
    if (!state.chapters.length) return;
    const lastIdx = state.chapters.length - 1;
    // Bidirectional toggle: clicking when already active removes the trailing ranking chapter.
    if (state.chapters[lastIdx].camera === 'ranking') {
      state.countMode = 'manual';
      state.customBoundaries = false;
      if (state.chapters.length > 1) {
        state.chapters.pop();
        state.count = state.chapters.length;
        state.activeChapterIdx = clamp(state.activeChapterIdx, 0, state.chapters.length - 1);
      } else {
        state.chapters[0].camera = 'follow';
        state.chapters[0].cameraLocked = false;
      }
      renderAll();
      notifyChange();
      fetchPreview({resetAll: false, keepCustomBoundaries: false, sendCameras: true});
      return;
    }
    const def = defaultOutroTrackAndSection();
    if (state.count < state.maxCount) {
      state.countMode = 'manual';
      state.count += 1;
      state.customBoundaries = false;
      const newIdx = state.chapters.length;
      const newCh = {
        index: newIdx,
        id: `ch-${newIdx + 1}`,
        i0: Math.max(0, state.observations - 1),
        i1: Math.max(0, state.observations - 1),
        fromDate: state.chapters[lastIdx]?.toDate || '',
        toDate: state.chapters[lastIdx]?.toDate || '',
        title: state.rankingSummary?.title || `${state.title || '数据'} · 排名落幕`,
        shortTitle: '排名落幕',
        role: 'ranking',
        autoCamera: 'ranking',
        camera: 'ranking',
        cameraLocked: true,
        autoTrack: def.track || state.chapters[lastIdx]?.track || null,
        track: def.track || state.chapters[lastIdx]?.track || null,
        trackLocked: Boolean(def.track),
        sectionId: '',
        sectionFrom: null,
        sectionTo: null,
        sectionLabel: '',
      };
      if (def.section) applyChapterSection(newCh, def.section);
      state.chapters.push(newCh);
      state.activeChapterIdx = newIdx;
    } else {
      const tail = state.chapters[lastIdx];
      tail.camera = 'ranking';
      tail.cameraLocked = true;
      if (def.track && !tail.trackLocked && getMusicMode() === 'library') {
        tail.track = def.track;
        tail.trackLocked = true;
        if (def.section) applyChapterSection(tail, def.section);
      }
      state.activeChapterIdx = lastIdx;
    }
    renderAll();
    notifyChange();
    fetchPreview({resetAll: false, keepCustomBoundaries: false, sendCameras: true});
  });

  if (splitStage && typeof ResizeObserver !== 'undefined') {
    new ResizeObserver(() => drawSplitBar()).observe(splitStage);
  }

  function bindMusicRow(row, trackId, trackTitle) {
    wireDraggable(row, () => ({kind: 'music', track: trackId}), `♪ ${trackTitle}`);
  }

  function bindMusicSectionPill(pill, trackId, trackTitle, sec) {
    wireDraggable(
      pill,
      () => ({
        kind: 'music-section',
        track: trackId,
        sectionId: sec.id,
        from: sec.from,
        to: sec.to,
        label: sec.label,
      }),
      `♪ ${trackTitle} · 段${sec.index} ${sec.label}`,
    );
  }

  function assignMusicToActiveChapter(trackId) {
    if (!state.chapters.length) return;
    const idx = clamp(state.activeChapterIdx, 0, state.chapters.length - 1);
    applyDrop({kind: 'music', track: trackId}, idx);
  }

  function assignMusicSectionToActiveChapter(trackId, sec) {
    if (!state.chapters.length || !sec) return;
    const idx = clamp(state.activeChapterIdx, 0, state.chapters.length - 1);
    applyDrop({
      kind: 'music-section',
      track: trackId,
      sectionId: sec.id,
      from: sec.from,
      to: sec.to,
      label: sec.label,
    }, idx);
  }

  function syncPreviewUI(previewState, pct = 0) {
    if (!cardsEl) return;
    for (const card of cardsEl.querySelectorAll('.chapter-card')) {
      const idx = Number(card.dataset.chapterIndex);
      const playing = Boolean(previewState && previewState.chapterIndex === idx);
      card.classList.toggle('is-previewing', playing);
      if (playing) card.style.setProperty('--preview-progress', pct.toFixed(1) + '%');
      else card.style.removeProperty('--preview-progress');
      const btn = card.querySelector('.ch-sec-preview-btn');
      if (!btn) continue;
      btn.classList.toggle('is-playing', playing);
      btn.setAttribute('aria-pressed', String(playing));
      btn.textContent = playing ? '■ 停止' : '▶ 试听';
    }
  }

  function getTrackChapterMap() {
    const map = new Map();
    if (getMusicMode() !== 'library') return map;
    for (const ch of state.chapters) {
      if (!ch.track) continue;
      if (!map.has(ch.track)) map.set(ch.track, []);
      map.get(ch.track).push(ch.index + 1);
    }
    return map;
  }

  function getAssignedTracks() {
    if (getMusicMode() !== 'library') return [];
    return state.chapters.map(c => c.track).filter(Boolean);
  }

  function getChapterPlan() {
    if (!state.ready || !state.chapters.length) return null;
    const mode = getMusicMode();
    return {
      count: state.count,
      boundaries: state.boundaries.slice(),
      chapters: state.chapters.map(ch => ({
        camera: ch.camera,
        ...(mode === 'library' && ch.track ? {track: ch.track} : {}),
        ...(mode === 'library' && ch.track && ch.sectionFrom != null && ch.sectionTo != null
          ? {sectionId: ch.sectionId, from: ch.sectionFrom, to: ch.sectionTo}
          : {}),
      })),
    };
  }

  function refreshView() {
    renderChapterCards();
    drawSplitBar();
  }

  return {
    setCameras,
    loadMarket: ({resetAll = true} = {}) => fetchPreview({resetAll}),
    bindMusicRow,
    bindMusicSectionPill,
    assignMusicToActiveChapter,
    assignMusicSectionToActiveChapter,
    syncPreviewUI,
    getTrackChapterMap,
    getAssignedTracks,
    getChapterPlan,
    refreshView,
    getState: () => state,
  };
}

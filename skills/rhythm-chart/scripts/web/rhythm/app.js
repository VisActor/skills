import {createChapterPlanner} from './chapter-planner.js';
import {bindInspector} from './inspector.js';
import {createNleTimeline} from './nle-timeline.js';
import {clamp, clock, fmtShort as fmtSecTime} from './shared.js';

const $ = id => document.getElementById(id);
const form = $('assets'), film = $('film');
const {music, market} = form.elements;
const clickTimbre = $('click-timbre');
const controls = [$('generate'), market];
const viewPanel = $('settings-panel'), previewTools = $('preview-tools');
let beatPreview = null, activeFilm = null;
let exportJob = null, exportStarting = false, exportStopping = false;
const exportStates = new Set(['rendering', 'cancelling']);
const exportPath = '/api/export';
let marketCatalogue = {}, marketCategories = {}, musicCatalogue = {}, musicCategories = {};
let musicMode = 'library', activeCategory = 'all', activeMarketCategory = 'all', selectedTracks = [];
let trackAssignMode = 'mood';
const libraryAudio = new Audio();
libraryAudio.preload = 'metadata';
let libraryPreviewId = null, libraryPreviewState = null, libraryPreviewRevision = 0, libraryPreviewRaf = 0;
const expandedTrackIds = new Set();
let autoExpandedOnce = false;
const musicModeButtons = [...document.querySelectorAll('[data-music-mode]')];
const inspector = bindInspector(jump);
let cachedPlanJson = null;
const chapterPlanner = createChapterPlanner({
  onChange: () => {
    cachedPlanJson = null;
    syncAssignedTracks();
    renderMusicList();
    syncMusicSelectionBar();
    syncView();
  },
  getMusicMode: () => musicMode,
  setMusicMode: next => setMusicMode(next),
  getMusicCatalogue: () => musicCatalogue,
  getMarketValue: () => market.value,
  getUploadFiles: () => ({
    quotes: form.elements.quotes.disabled ? null : (form.elements.quotes.files[0] ?? null),
    evidence: form.elements.evidence.disabled ? null : (form.elements.evidence.files[0] ?? null),
  }),
  onPreviewSection: (trackId, range, opts) => toggleLibraryPreview(trackId, range, opts),
  getPreviewState: () => libraryPreviewState,
});
const nle = createNleTimeline({
  root: $('nle-dock-view'),
  onSeek: at => { stopLibraryPreview(); jump(at); },
  onTogglePlay: toggleFilmPlay,
  onPlayFrom: at => playFilmFrom(at),
  onSfxPlayStart: () => { stopLibraryPreview(); film.contentWindow?.dataStory?.pause?.(); },
  getPlaybackState: () => film.contentWindow?.dataStory?.getState?.() ?? null,
  onPlayStateChange: playing => { if (playing) { stopLibraryPreview(); nle.stopSfx(); } },
  onStepFrame: delta => {
    stopLibraryPreview();
    const ds = film.contentWindow?.dataStory;
    if (ds?.stepFrame) ds.stepFrame(delta);
    else if (ds?.setTime) ds.setTime((ds.getState?.().time || 0) + delta / 30);
  },
  onRateChange: rate => film.contentWindow?.dataStory?.setRate?.(rate),
  onLoopChange: enabled => film.contentWindow?.dataStory?.setLoop?.(enabled),
  onLoopRangeChange: (start, end) => film.contentWindow?.dataStory?.setLoopRange?.(start, end),
  onVolumeChange: vol => film.contentWindow?.dataStory?.setVolume?.(vol),
  onMuteChange: muted => film.contentWindow?.dataStory?.setMuted?.(muted),
});

let activeBottomDockTab = 'chapters';
const DOCK_HEIGHT_KEY = 'rhythm.nleDockHeight';
const previewPanelEl = $('preview-panel');
const bottomDockEl = $('bottom-dock');
const dockResizerEl = $('bottom-dock-resizer');
const nleHeightBtn = $('nle-height-toggle');
let savedDockHeight = (() => {
  try {
    const v = Number(localStorage.getItem(DOCK_HEIGHT_KEY));
    return Number.isFinite(v) && v >= 200 ? v : null;
  } catch { return null; }
})();

function dockHeightBounds() {
  const panelH = previewPanelEl?.clientHeight || window.innerHeight || 720;
  const headH = previewPanelEl?.querySelector('.preview-head')?.offsetHeight || 40;
  const maxH = Math.max(240, Math.floor(panelH - headH - 135));
  return {minH: 210, maxH, defaultH: clamp(Math.round(panelH * 0.44), 300, Math.min(460, maxH)), tallH: clamp(Math.round(panelH * 0.68), 380, maxH)};
}

function applyDockHeight(px, {persist = false} = {}) {
  if (!bottomDockEl) return;
  const {minH, maxH, tallH} = dockHeightBounds();
  const next = clamp(Math.round(px), minH, maxH);
  bottomDockEl.style.setProperty('--dock-height', `${next}px`);
  savedDockHeight = next;
  if (persist) {
    try { localStorage.setItem(DOCK_HEIGHT_KEY, String(next)); } catch {}
  }
  if (nleHeightBtn) {
    const isTall = next >= Math.min(maxH - 12, tallH - 28);
    nleHeightBtn.setAttribute('aria-pressed', String(isTall));
    nleHeightBtn.textContent = isTall ? '⇕ 还原' : '⇕ 展开';
  }
  nle.refresh();
}

function toggleDockExpanded() {
  const {defaultH, tallH, maxH} = dockHeightBounds();
  const cur = bottomDockEl?.getBoundingClientRect().height || savedDockHeight || defaultH;
  const isTall = cur >= Math.min(maxH - 12, tallH - 28);
  applyDockHeight(isTall ? defaultH : tallH, {persist: true});
}

if (dockResizerEl && bottomDockEl) {
  let dragging = false;
  let startY = 0;
  let startH = 0;
  dockResizerEl.addEventListener('pointerdown', event => {
    if (!event.isPrimary || event.button !== 0) return;
    event.preventDefault();
    dragging = true;
    startY = event.clientY;
    startH = bottomDockEl.getBoundingClientRect().height;
    dockResizerEl.classList.add('is-dragging');
    dockResizerEl.setPointerCapture(event.pointerId);
    if (film) film.style.pointerEvents = 'none';
    document.body.style.cursor = 'ns-resize';
  });
  dockResizerEl.addEventListener('pointermove', event => {
    if (!dragging) return;
    const dy = startY - event.clientY;
    applyDockHeight(startH + dy, {persist: false});
  });
  const endResize = event => {
    if (!dragging) return;
    dragging = false;
    dockResizerEl.classList.remove('is-dragging');
    try { dockResizerEl.releasePointerCapture(event.pointerId); } catch {}
    if (film) film.style.pointerEvents = '';
    document.body.style.cursor = '';
    if (savedDockHeight !== null) {
      try { localStorage.setItem(DOCK_HEIGHT_KEY, String(savedDockHeight)); } catch {}
    }
    nle.refresh();
  };
  dockResizerEl.addEventListener('pointerup', endResize);
  dockResizerEl.addEventListener('pointercancel', endResize);
  dockResizerEl.addEventListener('dblclick', () => toggleDockExpanded());
}
nleHeightBtn?.addEventListener('click', () => toggleDockExpanded());
window.addEventListener('resize', () => {
  if (activeFilm && activeBottomDockTab === 'nle' && savedDockHeight !== null) {
    applyDockHeight(savedDockHeight, {persist: false});
  }
});

function setBottomDockTab(tab) {
  activeBottomDockTab = tab === 'nle' ? 'nle' : 'chapters';
  syncDock();
}

function syncDock() {
  const hasFilm = Boolean(activeFilm);
  const dockBar = $('bottom-dock-bar');
  const choreoEl = $('step-choreography');
  const audioDock = $('audio-dock');
  if (dockBar) dockBar.hidden = !hasFilm;
  const showNle = hasFilm && activeBottomDockTab === 'nle';
  if (audioDock) audioDock.hidden = !showNle;
  if (choreoEl) choreoEl.hidden = showNle;
  if (dockResizerEl) dockResizerEl.hidden = !showNle;
  bottomDockEl?.classList.toggle('is-nle-open', showNle);
  $('dock-tab-chapters')?.setAttribute('aria-selected', String(!showNle));
  $('dock-tab-nle')?.setAttribute('aria-selected', String(showNle));
  const stageActions = $('stage-actions');
  if (stageActions) stageActions.hidden = !hasFilm;
  if (showNle) {
    const {defaultH} = dockHeightBounds();
    applyDockHeight(savedDockHeight ?? defaultH, {persist: false});
  }
}

$('dock-tab-chapters')?.addEventListener('click', () => setBottomDockTab('chapters'));
$('dock-tab-nle')?.addEventListener('click', () => { if (activeFilm) setBottomDockTab('nle'); });

// Auto-reveal horizontal chapter strip when dragging or editing from the Right Column
const directorPanelEl = $('director-panel');
directorPanelEl?.addEventListener('dragstart', () => {
  if (activeFilm && activeBottomDockTab !== 'chapters') setBottomDockTab('chapters');
});
directorPanelEl?.addEventListener('touchstart', event => {
  if (activeFilm && activeBottomDockTab !== 'chapters' && event.target instanceof Element && event.target.closest('.tech-chip,.music-item,.music-sec-pill')) {
    setBottomDockTab('chapters');
  }
}, {passive: true});
for (const revealId of ['chapter-count-bar', 'chapter-reset-btn', 'chapter-split-stage', 'technique-auto-btn', 'music-auto-mood-btn', 'music-single-btn']) {
  $(revealId)?.addEventListener('pointerdown', () => {
    if (activeFilm && activeBottomDockTab !== 'chapters') setBottomDockTab('chapters');
  });
}

function toggleFilmPlay() {
  if (!activeFilm) return;
  stopLibraryPreview();
  nle.stopSfx();
  const ds = film.contentWindow?.dataStory;
  if (ds?.togglePlay) { ds.togglePlay(); return; }
  const playEl = film.contentDocument?.getElementById('play');
  if (playEl) playEl.click();
  else ds?.pause?.();
}

function playFilmFrom(at) {
  if (!activeFilm || !film.contentWindow?.dataStory) return;
  stopLibraryPreview();
  nle.stopSfx();
  const ds = film.contentWindow.dataStory;
  if (ds.seek) {
    ds.seek(at, {resume: true});
    nle.setTime(at);
    return;
  }
  ds.setTime(at);
  nle.setTime(at);
  const playEl = film.contentDocument?.getElementById('play');
  if (playEl && !ds.getState?.().playing) playEl.click();
}

function samePreviewTarget(a, b) {
  if (!a || !b) return false;
  return a.trackId === b.trackId
    && (a.sectionId ?? null) === (b.sectionId ?? null)
    && (a.chapterIndex ?? null) === (b.chapterIndex ?? null)
    && Math.abs((a.from ?? 0) - (b.from ?? 0)) < 0.05
    && Math.abs((a.to ?? 0) - (b.to ?? 0)) < 0.05;
}

function stopLibraryPreview() {
  ++libraryPreviewRevision;
  cancelAnimationFrame(libraryPreviewRaf);
  libraryPreviewRaf = 0;
  libraryAudio.pause();
  libraryAudio.removeAttribute('src');
  libraryAudio.load();
  const prev = libraryPreviewId || libraryPreviewState;
  libraryPreviewId = null;
  libraryPreviewState = null;
  if (prev) syncLibraryPreviewUI();
}

function syncLibraryPreviewUI() {
  const st = libraryPreviewState;
  const list = $('music-list');
  if (list) {
    for (const row of list.querySelectorAll('.music-item')) {
      const id = row.dataset.trackId;
      const playingWhole = Boolean(st && st.trackId === id && !st.sectionId && st.chapterIndex == null);
      const playingAny = Boolean(st && st.trackId === id);
      row.classList.toggle('is-playing', playingWhole);
      if (!playingWhole) row.style.removeProperty('--preview-progress');
      const btn = row.querySelector('.music-preview-btn');
      if (!btn) continue;
      btn.setAttribute('aria-pressed', String(playingWhole));
      btn.setAttribute('aria-label', `${playingWhole ? '停止试听' : '试听整曲'} ${musicCatalogue[id]?.name ?? id}`);
      btn.title = playingWhole ? '停止试听' : (playingAny ? '切换为整曲试听' : '试听整曲');
      btn.innerHTML = playingWhole
        ? '<svg viewBox="0 0 12 12" aria-hidden="true"><rect x="2" y="2" width="8" height="8" rx="1.2"/></svg>'
        : '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3 1.8L10.4 6 3 10.2z"/></svg>';
    }
    for (const pill of list.querySelectorAll('.music-sec-pill')) {
      const tid = pill.dataset.trackId;
      const sid = pill.dataset.sectionId;
      const playing = Boolean(st && st.trackId === tid && st.sectionId === sid && st.chapterIndex == null);
      pill.classList.toggle('is-playing', playing);
      if (!playing) pill.style.removeProperty('--preview-progress');
      const btn = pill.querySelector('.music-sec-play');
      if (!btn) continue;
      btn.setAttribute('aria-pressed', String(playing));
      btn.textContent = playing ? '■' : '▶';
      btn.title = playing ? '停止试听段落' : '试听此段落';
    }
  }
  chapterPlanner.syncPreviewUI(st, 0);
}

function tickLibraryPreview() {
  const st = libraryPreviewState;
  if (!st) return;
  const cur = libraryAudio.currentTime || 0;
  const dur = libraryAudio.duration || 0;
  const hasRange = Number.isFinite(st.from) && Number.isFinite(st.to) && st.to > st.from;
  if (hasRange && cur >= st.to - 0.03) {
    stopLibraryPreview();
    return;
  }
  const pct = hasRange
    ? clamp(((cur - st.from) / Math.max(0.1, st.to - st.from)) * 100, 0, 100)
    : (dur > 0 ? clamp((cur / dur) * 100, 0, 100) : 0);

  if (st.chapterIndex != null) {
    chapterPlanner.syncPreviewUI(st, pct);
  } else if (st.sectionId) {
    const pill = $('music-list')?.querySelector(
      `.music-sec-pill[data-track-id="${CSS.escape(st.trackId)}"][data-section-id="${CSS.escape(st.sectionId)}"]`,
    );
    if (pill) pill.style.setProperty('--preview-progress', pct.toFixed(1) + '%');
  } else {
    const row = $('music-list')?.querySelector(`.music-item[data-track-id="${CSS.escape(st.trackId)}"]`);
    if (row) row.style.setProperty('--preview-progress', pct.toFixed(1) + '%');
  }
  libraryPreviewRaf = requestAnimationFrame(tickLibraryPreview);
}

async function toggleLibraryPreview(id, range = null, {restart = false} = {}) {
  const nextState = {
    trackId: id,
    sectionId: range?.sectionId ?? null,
    chapterIndex: range?.chapterIndex ?? null,
    from: Number.isFinite(Number(range?.from)) ? Number(range.from) : null,
    to: Number.isFinite(Number(range?.to)) ? Number(range.to) : null,
  };
  if (!restart && samePreviewTarget(libraryPreviewState, nextState)) {
    stopLibraryPreview();
    return;
  }
  nle.stopSfx();
  film.contentWindow?.dataStory?.pause?.();
  const rev = ++libraryPreviewRevision;
  cancelAnimationFrame(libraryPreviewRaf);
  libraryPreviewId = id;
  libraryPreviewState = nextState;
  syncLibraryPreviewUI();
  try {
    const targetUrl = new URL(`/music/${encodeURIComponent(id)}.m4a`, location.href).href;
    if (libraryAudio.src !== targetUrl) {
      libraryAudio.src = targetUrl;
      libraryAudio.load();
    }
    const startAt = Number.isFinite(nextState.from) ? Math.max(0, nextState.from) : 0;
    if (libraryAudio.readyState < 1) {
      await new Promise((resolve, reject) => {
        const onMeta = () => { cleanup(); resolve(); };
        const onErr = () => { cleanup(); reject(new Error('audio load error')); };
        const cleanup = () => {
          libraryAudio.removeEventListener('loadedmetadata', onMeta);
          libraryAudio.removeEventListener('error', onErr);
        };
        libraryAudio.addEventListener('loadedmetadata', onMeta, {once: true});
        libraryAudio.addEventListener('error', onErr, {once: true});
      });
    }
    if (rev !== libraryPreviewRevision) return;
    libraryAudio.currentTime = Math.min(startAt, Math.max(0, (libraryAudio.duration || startAt) - 0.1));
    await libraryAudio.play();
    if (rev !== libraryPreviewRevision) return;
    tickLibraryPreview();
  } catch {
    if (rev === libraryPreviewRevision) stopLibraryPreview();
  }
}

libraryAudio.addEventListener('ended', () => { if (libraryPreviewId) stopLibraryPreview(); });
libraryAudio.addEventListener('error', () => { if (libraryPreviewId) stopLibraryPreview(); });

const workbench = document.querySelector('main');
const screens = [...document.querySelectorAll('.screen-tabs button')];
function showScreen(name) {
  workbench.dataset.screen = name;
  for (const button of screens) button.setAttribute('aria-pressed', String(button.dataset.screen === name));
}
for (const button of screens) button.addEventListener('click', () => showScreen(button.dataset.screen));

function bindTabs(id, onSelect) {
  const strip = $(id), tabs = [...strip.querySelectorAll('[role=tab]')];
  function select(name) {
    for (const tab of tabs) {
      const active = tab.getAttribute('aria-controls') === name;
      tab.setAttribute('aria-selected', String(active));
      tab.tabIndex = active ? 0 : -1;
      $(tab.getAttribute('aria-controls')).hidden = !active;
    }
    onSelect?.(name);
  }
  for (const tab of tabs) tab.addEventListener('click', () => select(tab.getAttribute('aria-controls')));
  strip.addEventListener('keydown', event => {
    const visibleTabs = tabs.filter(tab => !tab.hidden);
    const index = visibleTabs.indexOf(event.target);
    if (index < 0) return;
    const destinations = {
      ArrowLeft: (index + visibleTabs.length - 1) % visibleTabs.length,
      ArrowRight: (index + 1) % visibleTabs.length, Home: 0, End: visibleTabs.length - 1,
    };
    const next = destinations[event.key];
    if (next === undefined) return;
    event.preventDefault();
    visibleTabs[next].click();
    visibleTabs[next].focus();
  });
  return select;
}
const selectLibrary = bindTabs('library-tabs', name => { form.hidden = ['tracks', 'shots'].includes(name); });

for (const input of document.querySelectorAll('.file input')) {
  const label = input.nextElementSibling;
  const initial = label.textContent;
  input.addEventListener('change', () => {
    label.textContent = input.files[0]?.name ?? initial;
    label.title = input.files[0]?.name ?? '';
    if ((input.name === 'quotes' || input.name === 'evidence') && market.value === 'upload') {
      chapterPlanner.loadMarket({resetAll: true});
    }
  });
}

for (const [picker, id, input] of [
  [market, 'quotes-upload', form.elements.quotes],
  [market, 'evidence-upload', form.elements.evidence],
]) {
  const sync = () => {
    const upload = picker.value === 'upload';
    $(id).hidden = !upload;
    input.disabled = !upload;
  };
  picker.addEventListener('change', sync);
  sync();
}

function syncAssignedTracks() {
  const assigned = chapterPlanner.getAssignedTracks();
  if (assigned.length) {
    selectedTracks = [...new Set(assigned)];
  }
  syncMusicHidden();
}

function syncMusicHidden() {
  music.value = musicMode === 'library' ? (selectedTracks[0] ?? 'none') : musicMode;
}

function setMusicMode(nextMode) {
  musicMode = nextMode;
  if (musicMode !== 'library') stopLibraryPreview();
  for (const btn of musicModeButtons) btn.setAttribute('aria-pressed', String(btn.dataset.musicMode === musicMode));
  $('music-library-picker').hidden = musicMode !== 'library';
  const upload = musicMode === 'upload';
  $('audio-upload').hidden = !upload;
  form.elements.audio.disabled = !upload;
  if (musicMode === 'library' && !selectedTracks.length) {
    const first = Object.keys(musicCatalogue)[0];
    if (first) selectedTracks = [first];
  }
  chapterPlanner.refreshView();
  syncAssignedTracks();
  renderMusicList();
  syncMusicSelectionBar();
  if (musicMode === 'none') {
    showBeatPreview(null);
    if (activeFilm && !activeFilm.silent) clearPreview();
  }
  syncView();
}
for (const btn of musicModeButtons) btn.addEventListener('click', () => {
  if (btn.dataset.musicMode !== musicMode) setMusicMode(btn.dataset.musicMode);
});

function syncMusicSelectionBar() {
  const note = $('music-selection-note');
  if (!note) return;
  const st = chapterPlanner.getState();
  const activeIdx = Math.min(Math.max(0, st.activeChapterIdx || 0), Math.max(0, (st.chapters?.length || 1) - 1));
  if (!selectedTracks.length) {
    note.textContent = '拖曲目至章节卡片，或点击填入当前章节';
    return;
  }
  const uniqueNames = selectedTracks.map(id => musicCatalogue[id]?.name ?? id);
  if (uniqueNames.length === 1) {
    note.textContent = `当前编辑第 ${activeIdx + 1} 章 · 全片用「${uniqueNames[0]}」智能切段（可拖其他曲目至任意章节混切）`;
  } else {
    note.textContent = `当前编辑第 ${activeIdx + 1} 章 · 已配 ${uniqueNames.length} 曲：${uniqueNames.join(' · ')}`;
  }
}

const FALLBACK_TRACK_CAT = {
  xenogenesis: 'edm', unity: 'edm', monody: 'edm', 'sky-high': 'edm',
  'passo-funk': 'phonk', 'fearless-funk': 'phonk', barrete: 'phonk', collar: 'phonk',
  mortals: 'outro', royalty: 'outro', 'heroes-tonight': 'outro', invincible: 'outro', symbolism: 'outro',
};

function trackCategory(id, entry) {
  return entry?.category || FALLBACK_TRACK_CAT[id] || 'edm';
}

function renderMusicCategories() {
  const strip = $('music-categories');
  if (!strip) return;
  const available = new Set(Object.entries(musicCatalogue).map(([id, e]) => trackCategory(id, e)));
  const entries = Object.entries(musicCategories).filter(([key]) => key === 'all' || available.has(key));
  if (activeCategory !== 'all' && !available.has(activeCategory)) activeCategory = 'all';
  strip.replaceChildren(...entries.map(([key, label]) => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'music-cat';
    btn.setAttribute('role', 'tab');
    btn.setAttribute('aria-selected', String(activeCategory === key));
    btn.textContent = label;
    btn.addEventListener('click', () => {
      activeCategory = key;
      renderMusicCategories();
      renderMusicList();
    });
    return btn;
  }));
}

function renderMusicList() {
  const list = $('music-list');
  if (!list) return;
  const st = libraryPreviewState;
  const items = Object.entries(musicCatalogue)
    .filter(([id, entry]) => activeCategory === 'all' || trackCategory(id, entry) === activeCategory)
    .sort(([, a], [, b]) => Boolean(b.recommended) - Boolean(a.recommended));
  list.replaceChildren(...items.map(([id, entry]) => {
    const playingWhole = Boolean(st && st.trackId === id && !st.sectionId && st.chapterIndex == null);
    const sections = Array.isArray(entry.sections) ? entry.sections : [];
    const expanded = expandedTrackIds.has(id);

    const wrap = document.createElement('div');
    wrap.className = 'music-entry' + (expanded ? ' is-expanded' : '');

    const row = document.createElement('div');
    row.className = 'music-item' + (playingWhole ? ' is-playing' : '');
    row.dataset.trackId = id;
    row.setAttribute('role', 'listitem');
    row.setAttribute('tabindex', '0');
    row.setAttribute('aria-expanded', String(expanded));
    const grip = document.createElement('span');
    grip.className = 'drag-grip';
    grip.setAttribute('aria-hidden', 'true');
    grip.textContent = '⠿';
    const name = document.createElement('span');
    name.className = 'music-item-name';
    name.textContent = entry.name;
    const meta = document.createElement('span');
    meta.className = 'music-item-meta';
    const durStr = entry.seconds ? clock(Math.round(entry.seconds)).replace(/\.0$/, '') : '';
    meta.textContent = [entry.bpm ? `${entry.bpm}BPM` : '', durStr].filter(Boolean).join('·');

    const toggleExpand = () => {
      if (!sections.length) return;
      if (expandedTrackIds.has(id)) expandedTrackIds.delete(id);
      else expandedTrackIds.add(id);
      renderMusicList();
    };

    const secToggle = document.createElement('button');
    secToggle.type = 'button';
    secToggle.draggable = false;
    secToggle.className = 'music-sec-toggle';
    secToggle.hidden = sections.length === 0;
    secToggle.setAttribute('aria-expanded', String(expanded));
    secToggle.textContent = `${sections.length}段 ${expanded ? '▴' : '▾'}`;
    secToggle.title = expanded ? '收起可选段落' : `展开 ${sections.length} 个可选段落并拖拽`;
    secToggle.addEventListener('click', event => {
      event.stopPropagation();
      toggleExpand();
    });

    const previewBtn = document.createElement('button');
    previewBtn.type = 'button';
    previewBtn.draggable = false;
    previewBtn.className = 'music-preview-btn';
    previewBtn.setAttribute('aria-pressed', String(playingWhole));
    previewBtn.setAttribute('aria-label', `${playingWhole ? '停止试听' : '试听整曲'} ${entry.name}`);
    previewBtn.title = playingWhole ? '停止试听' : '试听整曲';
    previewBtn.innerHTML = playingWhole
      ? '<svg viewBox="0 0 12 12" aria-hidden="true"><rect x="2" y="2" width="8" height="8" rx="1.2"/></svg>'
      : '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3 1.8L10.4 6 3 10.2z"/></svg>';
    previewBtn.addEventListener('click', event => {
      event.stopPropagation();
      toggleLibraryPreview(id);
    });
    row.title = `${entry.name} · 点击展开分段，拖拽曲目或分段到下方章节`;
    row.append(grip, name, meta, secToggle, previewBtn);
    chapterPlanner.bindMusicRow(row, id, entry.name);
    row.addEventListener('click', toggleExpand);
    row.addEventListener('keydown', event => {
      if (event.target !== row) return;
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        toggleExpand();
      }
    });
    wrap.append(row);

    if (expanded && sections.length > 0) {
      const drawer = document.createElement('div');
      drawer.className = 'music-sections-drawer';
      drawer.setAttribute('role', 'list');
      drawer.setAttribute('aria-label', `${entry.name} 可选段落`);
      for (const sec of sections) {
        const playingSec = Boolean(st && st.trackId === id && st.sectionId === sec.id && st.chapterIndex == null);
        const pill = document.createElement('div');
        pill.className = 'music-sec-pill' + (playingSec ? ' is-playing' : '');
        pill.setAttribute('role', 'listitem');
        pill.tabIndex = 0;
        pill.dataset.trackId = id;
        pill.dataset.sectionId = sec.id;
        pill.title = `拖入下方章节，或点击试听此段（${fmtSecTime(sec.from)}–${fmtSecTime(sec.to)}）`;

        const pGrip = document.createElement('span');
        pGrip.className = 'drag-grip';
        pGrip.setAttribute('aria-hidden', 'true');
        pGrip.textContent = '⠿';

        const pText = document.createElement('span');
        pText.className = 'music-sec-label';
        pText.textContent = `段${sec.index} ${sec.label}`;

        const pTime = document.createElement('span');
        pTime.className = 'music-sec-time mono';
        pTime.textContent = `${fmtSecTime(sec.from)}–${fmtSecTime(sec.to)}`;

        const pPlay = document.createElement('button');
        pPlay.type = 'button';
        pPlay.draggable = false;
        pPlay.className = 'music-sec-play';
        pPlay.setAttribute('aria-pressed', String(playingSec));
        pPlay.setAttribute('aria-label', `${playingSec ? '停止试听' : '试听'} ${entry.name} 段${sec.index}`);
        pPlay.title = playingSec ? '停止试听段落' : '试听此段落';
        pPlay.textContent = playingSec ? '■' : '▶';
        pPlay.addEventListener('click', event => {
          event.stopPropagation();
          toggleLibraryPreview(id, {from: sec.from, to: sec.to, sectionId: sec.id});
        });

        pill.append(pGrip, pText, pTime, pPlay);
        chapterPlanner.bindMusicSectionPill(pill, id, entry.name, sec);
        pill.addEventListener('click', () => {
          toggleLibraryPreview(id, {from: sec.from, to: sec.to, sectionId: sec.id});
        });
        pill.addEventListener('keydown', event => {
          if (event.target !== pill) return;
          if (event.key === 'Enter' || event.key === ' ') {
            event.preventDefault();
            toggleLibraryPreview(id, {from: sec.from, to: sec.to, sectionId: sec.id});
          }
        });
        drawer.append(pill);
      }
      wrap.append(drawer);
    }
    return wrap;
  }));
}

function selectedMusic() {
  if (musicMode === 'none') return 'none';
  if (musicMode === 'upload') return form.elements.audio.files[0];
  return selectedTracks[0] || 'none';
}

function marketCategoryOf(entry) {
  return entry?.category || 'stocks';
}

function renderMarketCategories() {
  const strip = $('market-categories');
  if (!strip) return;
  const counts = {all: 0};
  for (const entry of Object.values(marketCatalogue)) {
    const cat = marketCategoryOf(entry);
    counts.all++;
    counts[cat] = (counts[cat] || 0) + 1;
  }
  const entries = Object.entries(marketCategories).filter(([key]) => key === 'all' || counts[key] > 0);
  if (activeMarketCategory !== 'all' && !counts[activeMarketCategory]) activeMarketCategory = 'all';
  const badge = $('market-count-badge');
  if (badge) {
    const label = marketCategories[activeMarketCategory] || '全部';
    const count = counts[activeMarketCategory] ?? counts.all;
    badge.textContent = activeMarketCategory === 'all' ? `共 ${counts.all} 组多年数据` : `${label} · ${count} 组`;
  }
  strip.replaceChildren(...entries.map(([key, label]) => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'music-cat';
    btn.setAttribute('role', 'tab');
    btn.setAttribute('aria-selected', String(activeMarketCategory === key));
    btn.textContent = `${label} ${counts[key] ?? 0}`;
    btn.addEventListener('click', () => {
      if (activeMarketCategory === key) return;
      activeMarketCategory = key;
      renderMarketCategories();
      renderMarketSelect();
    });
    return btn;
  }));
}

function renderMarketSelect() {
  const picker = market;
  const previous = picker.value;
  const groups = new Map();
  const options = [];
  const filtered = Object.entries(marketCatalogue)
    .filter(([, entry]) => activeMarketCategory === 'all' || marketCategoryOf(entry) === activeMarketCategory)
    .sort(([, a], [, b]) => Boolean(b.recommended) - Boolean(a.recommended));
  for (const [id, entry] of filtered) {
    const option = new Option(entry.seconds ? `${entry.name} · ${clock(Math.round(entry.seconds))}` : entry.name, id);
    const group = activeMarketCategory === 'all' ? entry.group : null;
    if (!group) {
      options.push(option);
      continue;
    }
    if (!groups.has(group)) {
      const section = document.createElement('optgroup');
      section.label = group;
      groups.set(group, section);
      options.push(section);
    }
    groups.get(group).append(option);
  }
  options.push(new Option('上传行情 CSV', 'upload'));
  picker.replaceChildren(...options);
  const validValues = new Set([...filtered.map(([id]) => id), 'upload']);
  if (previous === 'upload' && activeMarketCategory === 'all') {
    picker.value = 'upload';
  } else if (validValues.has(previous) && previous !== 'upload') {
    picker.value = previous;
  } else if (filtered.length) {
    picker.value = filtered[0][0];
  } else {
    picker.value = 'upload';
  }
  if (picker.value !== previous) picker.dispatchEvent(new Event('change', {bubbles: true}));
  else syncMarketInfo();
}

function syncDynamicBarSummary() {
  const enabledEl = $('dynamic-bar-enabled');
  const card = $('comp-dynamic-bar');
  const opts = $('dynamic-bar-options');
  if (enabledEl && card) {
    const enabled = Boolean(enabledEl.checked);
    card.dataset.enabled = String(enabled);
    if (opts) opts.hidden = !enabled;
  }
  const chEl = $('chapter-bar-enabled');
  const chCard = $('comp-chapter-bar');
  if (chEl && chCard) {
    chCard.dataset.enabled = String(Boolean(chEl.checked));
  }
}

function syncMarketInfo() {
  const entry = marketCatalogue[market.value];
  $('market-info').hidden = !entry?.source;
  if (entry?.source) {
    const length = {年频: 4, 月频: 7}[entry.period] ?? 10;
    const date = day => day.slice(0, length);
    const totalEvents = entry.chapterEvents ?? entry.events;
    const rkTag = entry.rankingCount ? ` · 榜${entry.rankingCount}` : '';
    $('market-coverage').textContent = `${entry.period} · ${date(entry.from)}—${date(entry.to)} · ${totalEvents}事件${rkTag}`;
    $('market-provider').href = entry.source;
  }
  syncDynamicBarSummary();
}
market.addEventListener('change', () => {
  syncMarketInfo();
  chapterPlanner.loadMarket({resetAll: true});
});

const DEFAULT_CHART_STYLES = {
  glow: 'K 线图',
  column: '柱状图',
  bar: '条形图',
  area: '面积图',
  waterfall: '瀑布图',
  polyline: '折线图',
  stepline: '阶梯折线图',
  baseline: '基准分界图',
  ribbon: '波幅通道图',
  lollipop: '棒棒糖图',
  treemap: '矩形树图',
  terrain3d: '山脉地形',
  ridge3d: '层峦波峰',
};

function syncChartTiles() {
  const grid = $('chart-grid');
  const val = $('chart')?.value || 'glow';
  if (!grid) return;
  for (const btn of grid.querySelectorAll('.chart-tile')) {
    const active = btn.dataset.chart === val;
    btn.setAttribute('aria-checked', String(active));
    btn.tabIndex = active ? 0 : -1;
  }
}

function renderChartTiles(entries = DEFAULT_CHART_STYLES, fallback = 'glow') {
  const grid = $('chart-grid');
  const input = $('chart');
  if (!grid || !input) return;
  const list = Object.entries(entries || DEFAULT_CHART_STYLES);
  const cur = Object.hasOwn(entries || {}, input.value) ? input.value : fallback;
  input.value = cur;
  grid.replaceChildren(...list.map(([key, label]) => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'chart-tile';
    btn.setAttribute('role', 'radio');
    btn.dataset.chart = key;
    btn.textContent = label;
    btn.title = label;
    btn.setAttribute('aria-checked', String(key === cur));
    btn.tabIndex = key === cur ? 0 : -1;
    btn.addEventListener('click', () => {
      if (input.value === key) return;
      input.value = key;
      syncChartTiles();
      syncView();
    });
    return btn;
  }));
}

$('chart-grid')?.addEventListener('keydown', event => {
  const tiles = [...($('chart-grid')?.querySelectorAll('.chart-tile') ?? [])];
  const idx = tiles.indexOf(event.target);
  if (idx < 0) return;
  const stepMap = {ArrowLeft: -1, ArrowRight: 1, ArrowUp: -3, ArrowDown: 3};
  const step = stepMap[event.key];
  if (step === undefined) return;
  event.preventDefault();
  const next = tiles[(idx + step + tiles.length) % tiles.length];
  next?.click();
  next?.focus();
});
renderChartTiles(DEFAULT_CHART_STYLES);

const aspectPicker = $('aspect');
const selectedAspect = () => aspectPicker.value;
const barChart = chart => ['column', 'bar', 'lollipop'].includes(chart);
const THEME_SWATCHES = {
  classic: ['#ff2452', '#00f296'],
  us: ['#00f090', '#ff2952'],
  ocean: ['#ff6e1a', '#00dcff'],
  ultraviolet: ['#ffca28', '#c04cff'],
  ice: ['#00f5d4', '#ff367e'],
  cyberpunk: ['#ff007f', '#00f0ff'],
  aurora: ['#22ff99', '#8b5cf6'],
  sunset: ['#ff9500', '#ff2a85'],
  emerald: ['#ffd447', '#18bfff'],
  lava: ['#ff4522', '#5e72ff'],
};

function viewSettings() {
  const chart = $('chart').value;
  const result = {
    aspect: selectedAspect(),
    chart,
    theme: $('chart-theme').value,
    dynamic_bar: Boolean($('dynamic-bar-enabled')?.checked ?? true),
    dynamic_bar_top: Number($('dynamic-bar-top')?.value || 5),
    dynamic_bar_pos: $('dynamic-bar-pos')?.value || 'top-right',
    chapter_bar: Boolean($('chapter-bar-enabled')?.checked ?? true),
  };
  if (barChart(chart)) result.bar_axis = $('bar-axis').value;
  return result;
}

function videoConfig() {
  const [a, b] = selectedAspect().split(':').map(Number);
  const scale = Math.min(Number($('resolution').value) / Math.min(a, b), 3840 / Math.max(a, b));
  const [width, height] = [a, b].map(side => Math.round(side * scale / 2) * 2);
  return {
    width,
    height,
    fps: Number($('fps').value),
    videoQuality: $('video-quality')?.value || 'ultra',
    audioBitrate: $('audio-bitrate')?.value || '320k',
  };
}
const exportConfig = ({width, height, fps, videoQuality, audioBitrate}) =>
  [width, height, fps, videoQuality || 'ultra', audioBitrate || '320k'].join('/');

function projectKey(view = viewSettings()) {
  const {audio, quotes, evidence} = form.elements;
  const sources = [audio, quotes, evidence].map(input => {
    const file = input.disabled ? null : input.files[0];
    return file ? [file.name, file.lastModified, file.size] : null;
  });
  if (cachedPlanJson === null) cachedPlanJson = JSON.stringify(chapterPlanner.getChapterPlan());
  return JSON.stringify([
    musicMode, musicMode === 'library' ? selectedTracks : music.value, market.value, ...sources, view,
    musicMode === 'none' ? null : clickTimbre.value, trackAssignMode, cachedPlanJson,
  ]);
}

function filmIsDirty(currentFilm) {
  return currentFilm.key !== projectKey();
}

function syncExport() {
  const config = videoConfig();
  const dirty = Boolean(activeFilm && filmIsDirty(activeFilm));
  $('exports').hidden = !activeFilm;
  const button = $('export-video');
  const cancel = $('cancel-export'), progress = $('export-progress');
  const stopping = exportStopping || exportJob?.state === 'cancelling';
  button.disabled = exportStarting || Boolean(exportJob) || !activeFilm || dirty;
  button.textContent = stopping ? '正在终止…' : exportJob ? `导出中 ${Math.floor(exportJob.progress * 100)}%` :
    exportStarting ? '导出中…' : dirty ? '重新生成后导出' : '导出 MP4';
  progress.hidden = !exportJob && !exportStarting;
  progress.value = exportJob?.progress ?? 0;
  cancel.hidden = !exportJob?.id;
  cancel.disabled = Boolean(stopping);
  const replacing = exportJob && activeFilm?.url === `/results/${exportJob.result}/`;
  $('video-download').hidden = dirty || Boolean(replacing) || activeFilm?.videoConfig !== exportConfig(config);
}

function syncView() {
  clickTimbre.disabled = musicMode === 'none';
  if (beatPreview && beatPreview.selection !== selectedMusic()) showBeatPreview(null);
  const barAxis = $('bar-axis');
  barAxis.hidden = barAxis.labels[0].hidden = !barChart($('chart').value);
  const swatch = $('theme-swatch');
  if (swatch) {
    const [upCol, dnCol] = THEME_SWATCHES[$('chart-theme').value] ?? THEME_SWATCHES.classic;
    swatch.style.setProperty('--up-col', upCol);
    swatch.style.setProperty('--dn-col', dnCol);
  }
  syncDynamicBarSummary();
  syncExport();
}

function showBeatPreview(result) {
  beatPreview = result;
  const tab = $('tracks-tab');
  tab.hidden = !result;
  if (!result && tab.getAttribute('aria-selected') === 'true') selectLibrary('materials');
  inspector.showRhythm(result?.rhythm ?? null);
}

previewTools.addEventListener('input', syncExport);
previewTools.addEventListener('change', syncExport);
$('reset-view').addEventListener('click', () => {
  for (const panel of [viewPanel, $('component-modules'), previewTools].filter(Boolean)) {
    for (const input of panel.querySelectorAll('input')) {
      if (input.type === 'checkbox' || input.type === 'radio') input.checked = input.defaultChecked;
      else input.value = input.defaultValue;
    }
    for (const select of panel.querySelectorAll('select')) {
      select.value = [...select.options].find(option => option.defaultSelected)?.value ?? select.options[0].value;
    }
  }
  if ($('chart')) $('chart').value = 'glow';
  syncChartTiles();
  syncView();
});

film.addEventListener('load', () => {
  try {
    const win = film.contentWindow;
    if (!win) return;
    const wake = () => nle.wake?.();
    win.addEventListener('filmplay', () => { stopLibraryPreview(); nle.stopSfx(); wake(); });
    win.addEventListener('filmpause', wake);
    win.addEventListener('filmstate', ev => {
      if (ev.detail) nle.syncTransportState(ev.detail);
      wake();
    });
    const initial = win.dataStory?.getState?.();
    if (initial) nle.syncTransportState(initial);
    wake();
    if (coverDialog?.open) renderCoverPreview();
  } catch {
    // Ignore cross-origin / about:blank load transitions.
  }
});

const stageSnapBtn = $('stage-snap');

stageSnapBtn?.addEventListener('click', () => film.contentWindow?.dataStory?.captureFrame?.());

// Global workbench playback shortcuts (works without clicking inside the iframe first)
document.addEventListener('keydown', event => {
  if (!activeFilm || coverDialog?.open || event.defaultPrevented || event.isComposing || event.ctrlKey || event.metaKey || event.altKey) return;
  const target = event.target;
  if (target instanceof Element && target.closest('input,select,textarea,[contenteditable]')) return;
  if (target instanceof Element && target.closest('#nle-viewport') && nle.hasSelectedSfx()) return;
  const ds = film.contentWindow?.dataStory;
  if (!ds) return;
  const key = event.key;
  const lower = key.toLowerCase();
  const st = ds.getState?.() || {time: 0, playing: false, duration: ds.duration || 0};
  const dur = st.duration || ds.duration || 0;

  if (event.code === 'Space' && !(target instanceof Element && target.closest('button,a,summary'))) {
    event.preventDefault();
    toggleFilmPlay();
  } else if (lower === 'k') {
    event.preventDefault();
    toggleFilmPlay();
  } else if (key === 'ArrowLeft' || lower === 'j') {
    event.preventDefault();
    const delta = lower === 'j' ? -10 : (event.shiftKey ? -1 : -5);
    if (ds.seek) ds.seek(st.time + delta, {resume: st.playing});
    else jump(clamp(st.time + delta, 0, dur));
  } else if (key === 'ArrowRight' || lower === 'l') {
    event.preventDefault();
    const delta = lower === 'l' ? 10 : (event.shiftKey ? 1 : 5);
    if (ds.seek) ds.seek(st.time + delta, {resume: st.playing});
    else jump(clamp(st.time + delta, 0, dur));
  } else if (key === ',' && !event.shiftKey) {
    event.preventDefault();
    ds.stepFrame?.(-1);
  } else if (key === '.' && !event.shiftKey) {
    event.preventDefault();
    ds.stepFrame?.(1);
  } else if (lower === 'm') {
    event.preventDefault();
    ds.setMuted?.(!st.muted);
  } else if (lower === 'r') {
    event.preventDefault();
    ds.setLoop?.(!st.loop);
  } else if (lower === 'c') {
    event.preventDefault();
    openCoverStudio();
  } else if (lower === 's') {
    event.preventDefault();
    ds.captureFrame?.();
  } else if (lower === 'i') {
    event.preventDefault();
    nle.setAbIn();
  } else if (lower === 'o') {
    event.preventDefault();
    nle.setAbOut();
  } else if (lower === 'x' && event.shiftKey) {
    event.preventDefault();
    nle.clearAb();
  } else if (key === 'Home') {
    event.preventDefault();
    if (ds.seek) ds.seek(0, {resume: st.playing});
    else jump(0);
  } else if (key === 'End') {
    event.preventDefault();
    jump(dur);
  } else if (/^[0-9]$/.test(key) && dur > 0) {
    event.preventDefault();
    const targetT = (Number(key) / 10) * dur;
    if (ds.seek) ds.seek(targetT, {resume: st.playing});
    else jump(targetT);
  }
});

function setMessage(element, copy, error = false) {
  element.textContent = copy;
  element.title = error ? copy : '';
  element.classList.toggle('error', error);
}
const status = (copy, error) => setMessage($('status'), copy, error);

async function requestJSON(path, options, failure = '请求失败。') {
  const response = await fetch(path, options);
  const result = await response.json();
  if (!response.ok || result.state === 'error') throw new Error(result.error ?? failure);
  return result;
}

async function generateFilm() {
  const selection = selectedMusic();
  const silent = selection === 'none';
  if (!selection) return status('请先选择音乐。', true);
  if (market.value === 'upload' && !form.elements.quotes.files.length) return status('请先选择行情 CSV。', true);
  const view = viewSettings(), key = projectKey(view);
  const body = new FormData(form);
  if (silent) {
    body.set('duration', '30');
  }
  body.set('view', JSON.stringify(view));
  body.set('track_assign', trackAssignMode);
  const chapterPlan = chapterPlanner.getChapterPlan();
  if (chapterPlan) {
    body.set('chapter_plan', JSON.stringify(chapterPlan));
  }
  if (!silent) {
    body.set('click_timbre', clickTimbre.value);
    const assigned = chapterPlanner.getAssignedTracks();
    const tracksToSend = assigned.length ? [...new Set(assigned)] : selectedTracks;
    if (musicMode === 'library' && tracksToSend.length) {
      body.set('music', assigned[0] || tracksToSend[0]);
      body.set('music_tracks', JSON.stringify(tracksToSend));
    }
  }

  controls.forEach(control => control.disabled = true);
  status('生成中…');
  let result;
  try {
    result = await requestJSON('/api/generate', {method: 'POST', body});
  } catch (error) {
    status(error.message, true);
    return;
  } finally {
    controls.forEach(control => control.disabled = false);
  }
  status('');
  if (key !== projectKey()) return;
  showBeatPreview(result.rhythm ? {selection, rhythm: result.rhythm} : null);
  showFilm(result, key);
  syncView();
}

function clearPreview() {
  film.src = 'about:blank';
  activeFilm = null;
  nle.setFilm(null);
  inspector.showShots(null);
  $('exports').hidden = true;
  $('exports').open = false;
  $('film-time').textContent = '';
  film.hidden = true;
  $('empty').hidden = false;
  syncDock();
}

form.addEventListener('submit', event => {
  event.preventDefault();
  generateFilm();
});
form.addEventListener('input', syncView);
form.addEventListener('change', syncView);

const exportStatus = (copy, error) => setMessage($('export-status'), copy, error);

async function watchExport(job) {
  let copy = '', failed = false;
  try {
    while (exportStates.has(job.state)) {
      if (exportJob?.id !== job.id) exportStopping = false;
      exportJob = job;
      syncExport();
      await new Promise(resolve => setTimeout(resolve, 900));
      const snapshot = await requestJSON(`${exportPath}/${job.result}`, undefined, '无法读取导出进度。');
      job = {result: job.result, ...snapshot};
    }
    if (job.state === 'cancelled') copy = '已终止导出。';
    if (job.state === 'ready' && activeFilm?.url === `/results/${job.result}/`) {
      activeFilm.videoConfig = exportConfig(job);
      $('video-download').href = job.url;
      $('video-download').download = `rhythm-chart-${job.width}x${job.height}-${job.fps}fps.mp4`;
    }
  } catch (error) {
    copy = error.message; failed = true;
  } finally {
    exportJob = null; exportStopping = false;
    syncExport();
    exportStatus(copy, failed);
  }
}

$('export-video').addEventListener('click', async () => {
  const preview = activeFilm;
  if (!preview || exportStarting || exportJob || filmIsDirty(preview)) return;
  const fields = new FormData();
  fields.set('resolution', $('resolution').value);
  fields.set('fps', $('fps').value);
  fields.set('video_quality', $('video-quality')?.value || 'ultra');
  fields.set('audio_bitrate', $('audio-bitrate')?.value || '320k');
  exportStarting = true;
  syncExport();
  exportStatus('');
  let job;
  try {
    const key = preview.url.split('/')[2];
    const response = await fetch(`${exportPath}/${key}`, {method: 'POST', body: fields});
    const result = await response.json();
    if (response.status === 409 && result.job) job = result.job;
    else if (response.ok) job = {result: key, ...result};
    else throw new Error(result.error ?? '视频导出失败。');
  } catch (error) {
    exportStatus(error.message, true);
  } finally {
    exportStarting = false;
    if (job) watchExport(job);
    else syncExport();
  }
});

$('cancel-export').addEventListener('click', async () => {
  const job = exportJob;
  if (!job || exportStopping || job.state === 'cancelling') return;
  exportStopping = true;
  syncExport();
  exportStatus('');
  try {
    await requestJSON(`${exportPath}/${job.result}/${job.id}`, {method: 'DELETE'}, '终止导出失败。');
  } catch (error) {
    if (exportJob?.id !== job.id) return;
    exportStopping = false;
    syncExport();
    exportStatus(error.message, true);
  }
});

async function findExport() {
  if (exportJob || exportStarting) return;
  try {
    const {job} = await requestJSON(exportPath);
    if (job && !exportJob && !exportStarting) watchExport(job);
  } catch {
    // Starting an export also checks for an active job.
  }
}

function jump(at) {
  if (activeFilm && film.contentWindow?.dataStory) {
    film.contentWindow.dataStory.setTime(at);
    nle.setTime(at);
    showScreen('preview');
  }
}

const coverDialog = $('cover-dialog');
const coverPreviewPortrait = $('cover-preview-portrait');
const coverPreviewLandscape = $('cover-preview-landscape');
const coverSizePortrait = $('cover-size-portrait');
const coverSizeLandscape = $('cover-size-landscape');
const coverDialogStatus = $('cover-dialog-status');
const coverModeSelect = $('cover-mode');
const coverKickerInput = $('cover-kicker');
const coverTitleInput = $('cover-title');
const coverTaglineInput = $('cover-tagline');
const coverDownloadButtons = [
  $('cover-confirm-download'),
  $('cover-download-3x4'),
  $('cover-download-4x3'),
].filter(Boolean);
const COVER_ASPECTS = ['3:4', '4:3'];
let coverRenderSeq = 0;

function setCoverDialogStatus(copy = '', {error = false, ok = false} = {}) {
  if (!coverDialogStatus) return;
  coverDialogStatus.textContent = copy;
  coverDialogStatus.classList.toggle('error', error);
  coverDialogStatus.classList.toggle('is-ok', ok && !error);
}

function coverDimensions(aspectStr, resolutionVal) {
  const [a, b] = String(aspectStr || '3:4').split(':').map(Number);
  const ra = a > 0 ? a : 3;
  const rb = b > 0 ? b : 4;
  const res = Math.max(480, Number(resolutionVal) || 1080);
  const scale = Math.min(res / Math.min(ra, rb), 3840 / Math.max(ra, rb));
  return {
    width: Math.round(ra * scale / 2) * 2,
    height: Math.round(rb * scale / 2) * 2,
  };
}

function resetCoverOverrides() {
  if (coverKickerInput) coverKickerInput.value = '';
  if (coverTitleInput) coverTitleInput.value = '';
  if (coverTaglineInput) coverTaglineInput.value = '';
  if (coverModeSelect) coverModeSelect.value = 'epic';
  setCoverDialogStatus('');
}

function buildCoverOptions({aspect = '3:4', forPreview = false} = {}) {
  const mInfo = marketCatalogue[market.value] || {};
  const targetRes = forPreview ? 720 : Number($('resolution')?.value || 1080);
  const {width, height} = coverDimensions(aspect, targetRes);
  return {
    width,
    height,
    aspect,
    chart: $('chart')?.value || 'glow',
    theme: $('chart-theme')?.value || 'classic',
    viewMode: coverModeSelect?.value || 'epic',
    marketId: market.value,
    marketName: mInfo.name || '',
    ticker: mInfo.ticker || '',
    group: mInfo.group || '',
    kicker: coverKickerInput?.value?.trim() || '',
    title: coverTitleInput?.value?.trim() || '',
    tagline: coverTaglineInput?.value?.trim() || '',
  };
}

function fallbackDownloadCanvasCover(opts) {
  const srcCanvas = film.contentDocument?.getElementById('film') || film.contentWindow?.dataStory?.canvas;
  if (!srcCanvas) return null;
  const off = document.createElement('canvas');
  off.width = opts.width;
  off.height = opts.height;
  const ctx = off.getContext('2d');
  ctx.fillStyle = '#03050a';
  ctx.fillRect(0, 0, off.width, off.height);
  const sc = Math.max(off.width / Math.max(1, srcCanvas.width), off.height / Math.max(1, srcCanvas.height));
  const dw = srcCanvas.width * sc, dh = srcCanvas.height * sc;
  ctx.drawImage(srcCanvas, (off.width - dw) * 0.5, (off.height - dh) * 0.5, dw, dh);
  const fname = `${(opts.title || opts.marketName || 'rhythm-chart').replace(/[\\/:*?"<>|\s]+/g, '-').slice(0, 36)}-封面-${off.width}x${off.height}.png`;
  const link = document.createElement('a');
  link.href = off.toDataURL('image/png');
  link.download = fname;
  link.click();
  return {filename: fname, width: off.width, height: off.height};
}

async function renderCoverPreview() {
  if (!coverDialog?.open || !activeFilm) return;
  const ds = film.contentWindow?.dataStory;
  if (!ds?.renderCover) return;
  const seq = ++coverRenderSeq;
  const exportRes = Number($('resolution')?.value || 1080);
  const dims34 = coverDimensions('3:4', exportRes);
  const dims43 = coverDimensions('4:3', exportRes);
  if (coverSizePortrait) coverSizePortrait.value = `${dims34.width}×${dims34.height} PNG`;
  if (coverSizeLandscape) coverSizeLandscape.value = `${dims43.width}×${dims43.height} PNG`;

  const jobs = [];
  if (coverPreviewPortrait) {
    jobs.push(ds.renderCover(coverPreviewPortrait, buildCoverOptions({aspect: '3:4', forPreview: true})));
  }
  if (coverPreviewLandscape) {
    jobs.push(ds.renderCover(coverPreviewLandscape, buildCoverOptions({aspect: '4:3', forPreview: true})));
  }
  await Promise.all(jobs);
  if (seq !== coverRenderSeq) return;
}

async function triggerCoverDownload(aspects = COVER_ASPECTS) {
  if (!activeFilm) return;
  const list = Array.isArray(aspects) && aspects.length ? aspects : COVER_ASPECTS;
  const ds = film.contentWindow?.dataStory;
  const label = list.length > 1 ? '3:4 + 4:3 双封面' : `${list[0]} 封面`;
  exportStatus(`正在生成高清 ${label}…`);
  setCoverDialogStatus(`正在生成 ${label}…`);
  coverDownloadButtons.forEach(btn => { btn.disabled = true; });
  try {
    const results = [];
    for (let i = 0; i < list.length; i++) {
      if (i > 0) await new Promise(resolve => setTimeout(resolve, 280));
      const opts = buildCoverOptions({aspect: list[i], forPreview: false});
      const info = ds?.downloadCover
        ? await ds.downloadCover(opts)
        : fallbackDownloadCanvasCover(opts);
      if (info) results.push({aspect: list[i], ...info});
    }
    if (results.length) {
      const summary = results.map(r => `${r.aspect} (${r.width}×${r.height})`).join(' + ');
      exportStatus(`已下载主题封面：${summary} PNG`);
      setCoverDialogStatus(`已下载：${summary}`, {ok: true});
    } else {
      exportStatus('影片尚未就绪，请稍后重试。', true);
      setCoverDialogStatus('影片尚未就绪，请稍后重试。', {error: true});
    }
  } catch (error) {
    const msg = error?.message || '封面生成失败。';
    exportStatus(msg, true);
    setCoverDialogStatus(msg, {error: true});
  } finally {
    coverDownloadButtons.forEach(btn => { btn.disabled = false; });
  }
}

function openCoverStudio() {
  if (!activeFilm || !coverDialog) return;
  $('exports').open = false;
  setCoverDialogStatus('');
  const ds = film.contentWindow?.dataStory;
  if (ds?.getCoverDefaults) {
    const mInfo = marketCatalogue[market.value] || {};
    const defs = ds.getCoverDefaults({
      marketId: market.value,
      marketName: mInfo.name || '',
      ticker: mInfo.ticker || '',
      group: mInfo.group || '',
    });
    if (coverKickerInput) coverKickerInput.placeholder = defs.kicker || '自动提炼类别与跨度';
    if (coverTitleInput) coverTitleInput.placeholder = defs.title || '自动提炼主题主标题';
    if (coverTaglineInput) coverTaglineInput.placeholder = defs.tagline || '自动提炼主题钩子';
  }
  if (!coverDialog.open) coverDialog.showModal();
  renderCoverPreview();
}

$('cover-download')?.addEventListener('click', () => {
  $('exports').open = false;
  triggerCoverDownload(COVER_ASPECTS);
});

$('cover-studio-open')?.addEventListener('click', openCoverStudio);
$('cover-studio-open-menu')?.addEventListener('click', openCoverStudio);

$('cover-close')?.addEventListener('click', () => coverDialog?.close());
coverDialog?.addEventListener('click', event => {
  if (event.target === coverDialog) coverDialog.close();
});
$('cover-reset-copy')?.addEventListener('click', () => {
  resetCoverOverrides();
  renderCoverPreview();
});
$('cover-download-3x4')?.addEventListener('click', () => triggerCoverDownload(['3:4']));
$('cover-download-4x3')?.addEventListener('click', () => triggerCoverDownload(['4:3']));
$('cover-confirm-download')?.addEventListener('click', () => triggerCoverDownload(COVER_ASPECTS));
for (const el of [coverModeSelect, coverKickerInput, coverTitleInput, coverTaglineInput]) {
  el?.addEventListener('input', renderCoverPreview);
  el?.addEventListener('change', renderCoverPreview);
}

function showFilm({report, url, aspect}, key) {
  resetCoverOverrides();
  activeFilm = {url, key, silent: Boolean(report.silent), videoConfig: null, report, aspect: aspect || selectedAspect()};
  const playerURL = url + 'film.html';
  film.src = playerURL + '?embed=1';
  $('film-download').href = playerURL;
  $('film-video-json').href = url + 'video.json';
  film.hidden = false;
  $('empty').hidden = true;
  stopLibraryPreview();
  $('film-time').textContent = clock(report.length);
  $('exports').hidden = false;
  $('exports').open = false;
  inspector.showShots(report);
  nle.setFilm(report, url);
  activeBottomDockTab = 'nle';
  syncDock();
  syncExport();
  showScreen('preview');
  $('preview-title').focus({preventScroll: true});
}

async function loadLibrary() {
  try {
    const catalogue = await requestJSON('/api/catalogue');
    marketCatalogue = catalogue.markets;
    marketCategories = catalogue.marketCategories ?? {
      all: '全部', stocks: '全球股市', crypto: '币圈风云', macro: '黄金原油与利率', society: '人口与地球变迁',
    };
    musicCatalogue = catalogue.music ?? {};
    musicCategories = catalogue.musicCategories ?? {all: '全部', edm: '高燃电音', phonk: '强拍卡点'};
    renderMarketCategories();
    renderMarketSelect();
    const defaultMusic = catalogue.defaultTrack;
    if (Object.hasOwn(musicCatalogue, defaultMusic)) {
      selectedTracks = [defaultMusic];
      setMusicMode('library');
    } else if (Object.keys(musicCatalogue).length) {
      selectedTracks = [Object.keys(musicCatalogue)[0]];
      setMusicMode('library');
    } else {
      setMusicMode('none');
    }
    renderMusicCategories();
    renderMusicList();
    syncMusicSelectionBar();
    syncMarketInfo();
    chapterPlanner.setCameras(catalogue.chapterCameras);
    chapterPlanner.loadMarket({resetAll: true});
    if (catalogue.charts) {
      renderChartTiles(catalogue.charts, 'glow');
    }
    for (const [id, entries, fallback] of [
      ['chart-theme', catalogue.chartThemes, 'classic'],
      ['bar-axis', catalogue.barAxes, 'scene'],
    ]) {
      if (!entries) continue;
      const picker = $(id), selected = picker.value;
      picker.replaceChildren(...Object.entries(entries).map(([key, label]) => new Option(label, key, key === fallback)));
      picker.value = Object.hasOwn(entries, selected) ? selected : fallback;
    }
    if (catalogue.clickTimbres) {
      const selected = clickTimbre.value;
      const nodes = [new Option('关闭（仅原曲与特效音）', 'none', true)];
      for (const [group, entries] of Object.entries(catalogue.clickTimbres)) {
        const section = document.createElement('optgroup');
        section.label = group;
        for (const [key, label] of Object.entries(entries)) section.append(new Option(label, key, false));
        nodes.push(section);
      }
      clickTimbre.replaceChildren(...nodes);
      clickTimbre.value = [...clickTimbre.options].some(o => o.value === selected) ? selected : 'none';
    }
    syncView();
    syncDock();
  } catch (error) {
    status(error.message, true);
  }
}

loadLibrary();
findExport();
window.addEventListener('focus', findExport);
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) nle.wake?.();
});

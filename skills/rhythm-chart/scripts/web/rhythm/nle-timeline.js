import {
  TRACK_PALETTE, describeHover, drawNleCanvas, findSfxAt, findSfxPartAt,
  packSfxRows, partRoleStyle, sfxLaneHeight, sfxPartsLaneHeight, sfxStyle,
} from './nle-renderer.js';
import {createSfxPlayer} from './sfx-player.js';
import {VOL_ICONS, clamp, clock} from './shared.js';

export function createNleTimeline({
  root, onSeek, onTogglePlay, onPlayFrom, onSfxPlayStart, getPlaybackState, onPlayStateChange,
  onStepFrame, onRateChange, onLoopChange, onLoopRangeChange, onVolumeChange, onMuteChange,
}) {
  const viewport = root.querySelector('#nle-viewport');
  const stage = root.querySelector('#nle-stage');
  const canvas = root.querySelector('#nle-canvas');
  const headersEl = root.querySelector('#nle-headers');
  const playheadEl = root.querySelector('#nle-playhead');
  const startBtn = root.querySelector('#nle-start');
  const prevMarkerBtn = root.querySelector('#nle-prev-marker');
  const stepBackBtn = root.querySelector('#nle-step-back');
  const playBtn = root.querySelector('#nle-play');
  const stepFwdBtn = root.querySelector('#nle-step-fwd');
  const nextMarkerBtn = root.querySelector('#nle-next-marker');
  const timeEl = root.querySelector('#nle-time');
  const rateSelect = root.querySelector('#nle-rate');
  const loopBtn = root.querySelector('#nle-loop');
  const abInBtn = root.querySelector('#nle-ab-in');
  const abOutBtn = root.querySelector('#nle-ab-out');
  const abClearBtn = root.querySelector('#nle-ab-clear');
  const volGroup = root.querySelector('#nle-vol-group');
  const muteBtn = root.querySelector('#nle-mute');
  const volumeSlider = root.querySelector('#nle-volume');
  const zoomLabel = root.querySelector('#nle-zoom-label');
  const zoomOutBtn = root.querySelector('#nle-zoom-out');
  const zoomInBtn = root.querySelector('#nle-zoom-in');
  const zoomFitBtn = root.querySelector('#nle-zoom-fit');
  const tooltip = root.querySelector('#nle-tooltip');

  let abIn = null;
  let abOut = null;
  let lastTransportKey = '';

  const sfxBar = root.querySelector('#nle-sfx-bar');
  const sfxDot = root.querySelector('#nle-sfx-dot');
  const sfxTitle = root.querySelector('#nle-sfx-title');
  const sfxMeta = root.querySelector('#nle-sfx-meta');
  const sfxLayers = root.querySelector('#nle-sfx-layers');
  const sfxPrevBtn = root.querySelector('#nle-sfx-prev');
  const sfxNextBtn = root.querySelector('#nle-sfx-next');
  const sfxReplayBtn = root.querySelector('#nle-sfx-replay');
  const sfxFocusBtn = root.querySelector('#nle-sfx-focus');
  const sfxMixBtn = root.querySelector('#nle-sfx-mix');
  const sfxPartsToggleBtn = root.querySelector('#nle-sfx-parts-toggle');
  const sfxCloseBtn = root.querySelector('#nle-sfx-close');
  const sfxPartsWrap = root.querySelector('#nle-sfx-parts-wrap');
  const sfxPartsCount = root.querySelector('#nle-sfx-parts-count');
  const sfxPartsRuler = root.querySelector('#nle-sfx-parts-ruler');
  const sfxPartsList = root.querySelector('#nle-sfx-parts-list');
  const sfxResetMsBtn = root.querySelector('#nle-sfx-reset-ms');

  let report = null;
  let resultBaseUrl = '';
  let duration = 0;
  let zoom = 1;
  let lanes = [];
  let totalHeight = 0;
  let contentWidth = 0;
  let playheadTime = 0;
  let isPlaying = false;
  let scrubbing = false;
  let rafId = 0;
  let trackColorMap = new Map();

  let selectedSfxId = null;
  let hoveredSfxId = null;
  let hoveredPartId = null;
  let sfxSoloMode = false;
  let showInlineParts = false;
  let showPartsBreakdown = true;
  let mutedPartIds = new Set();
  let soloPartIds = new Set();
  let renderedPartsEventId = null;

  const RULER_H = 22;

  const sfx = createSfxPlayer({
    onStart(from) {
      playheadTime = from;
      isPlaying = false;
      syncSfxBar();
      syncPartPlayStates(from);
      updatePlayheadDom();
      draw();
    },
    onStop() {
      syncSfxBar();
      syncPartPlayStates(null);
      updatePlayheadDom();
      draw();
    },
    onClipEnd() {
      const clipEv = selectedSfx();
      if (clipEv) {
        playheadTime = clipEv.at;
        updatePlayheadDom();
      }
      syncPartPlayStates(null);
    },
  });

  function sfxList() {
    return report?.timeline?.sfxEvents || [];
  }

  function hasSfxBank() {
    return Boolean(report?.timeline?.sfxBank && resultBaseUrl);
  }

  function canAuditionSfx() {
    return hasSfxBank() || sfx.hasAudio();
  }

  function selectedSfx() {
    if (selectedSfxId === null) return null;
    return sfxList().find(e => e.id === selectedSfxId) || null;
  }

  function stopSfx() {
    sfx.stop();
  }

  function playSfxRange(start, end = null, clipId = null) {
    if (!sfx.hasAudio()) return;
    onSfxPlayStart?.();
    sfx.playRange(start, end, clipId, duration);
    wakeSync();
  }

  function activePartIdsFor(ev) {
    const parts = ev?.parts || [];
    if (!parts.length) return [];
    if (soloPartIds.size > 0) {
      return parts.filter(p => soloPartIds.has(p.pid)).map(p => p.pid);
    }
    if (mutedPartIds.size > 0) {
      return parts.filter(p => !mutedPartIds.has(p.pid)).map(p => p.pid);
    }
    return parts.map(p => p.pid);
  }

  function isMsFiltered(ev) {
    const parts = ev?.parts || [];
    if (parts.length <= 1) return false;
    return soloPartIds.size > 0 || mutedPartIds.size > 0;
  }

  function auditionSfxEvent(ev) {
    if (!ev || !canAuditionSfx()) return;
    onSfxPlayStart?.();
    if (hasSfxBank()) {
      const filtered = isMsFiltered(ev);
      let clipUrl = `${resultBaseUrl}sfx/event/${ev.id}.wav`;
      if (filtered) {
        const pids = activePartIdsFor(ev);
        clipUrl += `?parts=${pids.join(',')}`;
      }
      sfx.playClipUrl(clipUrl, {start: ev.from, end: ev.to, clipId: ev.id, partId: null});
      wakeSync();
      return;
    }
    const from = Math.max(0, ev.from - 0.02);
    const to = Math.min(duration, Math.max(ev.to + 0.08, ev.from + 0.25));
    playSfxRange(from, to, ev.id);
  }

  function auditionSfxPart(ev, part) {
    if (!ev || !part) return;
    if (sfx.activePartId() === part.pid) {
      stopSfx();
      return;
    }
    if (!hasSfxBank()) {
      auditionSfxEvent(ev);
      return;
    }
    onSfxPlayStart?.();
    const clipUrl = `${resultBaseUrl}sfx/part/${part.pid}.wav`;
    sfx.playClipUrl(clipUrl, {start: part.from, end: part.to, clipId: ev.id, partId: part.pid});
    wakeSync();
  }

  function fmtPan(pan) {
    const v = Number(pan) || 0;
    if (Math.abs(v) < 0.04) return '';
    return v < 0 ? `L${Math.round(-v * 100)}` : `R${Math.round(v * 100)}`;
  }

  function renderPartsBreakdown(ev) {
    if (!sfxPartsWrap || !sfxPartsList || !sfxPartsRuler) return;
    const parts = ev?.parts || [];
    const shouldShow = Boolean(ev && parts.length > 0 && showPartsBreakdown);
    sfxPartsWrap.hidden = !shouldShow;
    if (sfxPartsToggleBtn) {
      sfxPartsToggleBtn.hidden = !parts.length;
      sfxPartsToggleBtn.setAttribute('aria-expanded', String(shouldShow));
      sfxPartsToggleBtn.textContent = shouldShow ? `收起组成 (${parts.length})` : `展开组成 (${parts.length})`;
    }
    if (!shouldShow) return;

    const filtered = isMsFiltered(ev);
    if (sfxResetMsBtn) sfxResetMsBtn.hidden = !filtered;
    if (sfxPartsCount) {
      const activeCnt = activePartIdsFor(ev).length;
      sfxPartsCount.textContent = filtered
        ? `组成音 ${activeCnt}/${parts.length}`
        : `组成音 (${parts.length})`;
    }

    // Only rebuild DOM rows when selected event changes.
    if (renderedPartsEventId !== ev.id) {
      renderedPartsEventId = ev.id;
      const evFrom = ev.from;
      const evSpan = Math.max(0.08, ev.to - ev.from);
      const anchorPct = clamp(((ev.at - evFrom) / evSpan) * 100, 0, 100);

      // Local ruler ticks.
      const tickStep = [0.05, 0.1, 0.25, 0.5, 1.0, 2.0].find(s => evSpan / s <= 7) || 2.0;
      const rulerNodes = [];
      for (let dt = 0; dt <= evSpan + 1e-4; dt += tickStep) {
        const pct = clamp((dt / evSpan) * 100, 0, 100);
        if (pct > 94) continue;
        const tk = document.createElement('span');
        tk.className = 'nle-part-tick';
        tk.style.left = `${pct.toFixed(2)}%`;
        tk.textContent = `+${dt.toFixed(tickStep < 0.1 ? 2 : 1)}s`;
        rulerNodes.push(tk);
      }
      if (anchorPct > 3 && anchorPct < 97) {
        const anc = document.createElement('span');
        anc.className = 'nle-part-anchor-tag';
        anc.style.left = `${anchorPct.toFixed(2)}%`;
        anc.textContent = `触发 ${clock(ev.at, 2)}`;
        rulerNodes.push(anc);
      }
      sfxPartsRuler.replaceChildren(...rulerNodes);

      const showMs = parts.length > 1 && hasSfxBank();
      const rows = parts.map(part => {
        const pst = partRoleStyle(part.role);
        const row = document.createElement('div');
        row.className = 'nle-part-row';
        row.dataset.partId = String(part.pid);
        row.setAttribute('role', 'listitem');

        const meta = document.createElement('div');
        meta.className = 'nle-part-meta';

        const playPBtn = document.createElement('button');
        playPBtn.type = 'button';
        playPBtn.className = 'nle-part-play';
        playPBtn.dataset.partPlay = String(part.pid);
        playPBtn.setAttribute('aria-pressed', 'false');
        playPBtn.title = `独立试听组成音：${part.label} (${part.tag})`;
        playPBtn.textContent = '▶';
        playPBtn.addEventListener('click', e => {
          e.stopPropagation();
          auditionSfxPart(ev, part);
        });
        meta.append(playPBtn);

        if (showMs) {
          const msWrap = document.createElement('span');
          msWrap.className = 'nle-part-ms';
          const mBtn = document.createElement('button');
          mBtn.type = 'button';
          mBtn.dataset.act = 'mute';
          mBtn.dataset.partId = String(part.pid);
          mBtn.setAttribute('aria-pressed', 'false');
          mBtn.title = '静音此组成音（点击“独奏单条”听差异）';
          mBtn.textContent = 'M';
          mBtn.addEventListener('click', e => {
            e.stopPropagation();
            if (mutedPartIds.has(part.pid)) mutedPartIds.delete(part.pid);
            else {
              mutedPartIds.add(part.pid);
              soloPartIds.delete(part.pid);
            }
            syncSfxBar();
            if (sfx.activeClipId() === ev.id && sfx.activePartId() === null) auditionSfxEvent(ev);
          });
          const sBtn = document.createElement('button');
          sBtn.type = 'button';
          sBtn.dataset.act = 'solo';
          sBtn.dataset.partId = String(part.pid);
          sBtn.setAttribute('aria-pressed', 'false');
          sBtn.title = '独奏此组成音（可多选组合试听）';
          sBtn.textContent = 'S';
          sBtn.addEventListener('click', e => {
            e.stopPropagation();
            if (soloPartIds.has(part.pid)) soloPartIds.delete(part.pid);
            else {
              soloPartIds.add(part.pid);
              mutedPartIds.delete(part.pid);
            }
            syncSfxBar();
            if (sfx.activeClipId() === ev.id && sfx.activePartId() === null) auditionSfxEvent(ev);
          });
          msWrap.append(mBtn, sBtn);
          meta.append(msWrap);
        }

        const barAccent = document.createElement('span');
        barAccent.className = 'nle-part-role-bar';
        barAccent.style.background = pst.border;
        barAccent.title = pst.label;

        const names = document.createElement('div');
        names.className = 'nle-part-names';
        const lblEl = document.createElement('span');
        lblEl.className = 'nle-part-label';
        lblEl.textContent = part.label || part.tag;
        lblEl.title = `${part.label} (${part.tag}) · ${pst.label}`;
        const tagEl = document.createElement('span');
        tagEl.className = 'nle-part-tag mono';
        tagEl.textContent = part.tag;
        names.append(lblEl, tagEl);

        meta.append(barAccent, names);

        const laneEl = document.createElement('div');
        laneEl.className = 'nle-part-lane';
        laneEl.addEventListener('click', () => auditionSfxPart(ev, part));

        const anchorLine = document.createElement('div');
        anchorLine.className = 'nle-part-anchor';
        anchorLine.style.left = `${anchorPct.toFixed(2)}%`;
        laneEl.append(anchorLine);

        const leftPct = clamp(((part.from - evFrom) / evSpan) * 100, 0, 98.5);
        const rawW = ((part.to - part.from) / evSpan) * 100;
        const widthPct = clamp(rawW, 1.8, 100 - leftPct);

        const bar = document.createElement('div');
        bar.className = 'nle-part-bar';
        bar.style.left = `${leftPct.toFixed(2)}%`;
        bar.style.width = `${widthPct.toFixed(2)}%`;
        bar.style.setProperty('--part-fill', pst.fill);
        bar.style.setProperty('--part-border', pst.border);
        bar.style.setProperty('--part-wave', pst.wave);

        const pDur = Math.max(0.01, part.to - part.from);
        const relStart = part.from - evFrom;
        const dbStr = part.gainDb != null ? `${part.gainDb > 0 ? '+' : ''}${part.gainDb}dB` : '';
        const panStr = fmtPan(part.pan);
        bar.title = `点击独立试听：${part.label} (${part.tag})\n起止：${clock(part.from, 2)}–${clock(part.to, 2)} (+${relStart.toFixed(2)}s, 时长 ${pDur.toFixed(2)}s)\n电平：${dbStr || '0dB'}${panStr ? ` · 声像 ${panStr}` : ''}`;

        const pWave = part.wave || [];
        if (pWave.length) {
          const waveEl = document.createElement('div');
          waveEl.className = 'nle-part-wave';
          for (const amp of pWave) {
            const bi = document.createElement('i');
            bi.style.height = `${Math.max(12, Math.min(100, Number(amp) || 0))}%`;
            waveEl.append(bi);
          }
          bar.append(waveEl);
        }

        const infoEl = document.createElement('span');
        infoEl.className = 'nle-part-bar-info';
        infoEl.textContent = [
          `${pDur.toFixed(2)}s`,
          dbStr,
          panStr,
        ].filter(Boolean).join(' · ');
        bar.append(infoEl);

        const ph = document.createElement('div');
        ph.className = 'nle-part-playhead';
        ph.hidden = true;
        laneEl.append(bar, ph);

        row.append(meta, laneEl);
        return row;
      });
      sfxPartsList.replaceChildren(...rows);
    }

    // Sync M/S button states without rebuilding DOM.
    const activeSet = new Set(activePartIdsFor(ev));
    for (const row of sfxPartsList.querySelectorAll('.nle-part-row')) {
      const pid = Number(row.dataset.partId);
      const isMuted = !activeSet.has(pid);
      row.classList.toggle('is-muted', isMuted);
      const mBtn = row.querySelector('[data-act="mute"]');
      const sBtn = row.querySelector('[data-act="solo"]');
      if (mBtn) mBtn.setAttribute('aria-pressed', String(mutedPartIds.has(pid)));
      if (sBtn) sBtn.setAttribute('aria-pressed', String(soloPartIds.has(pid)));
    }
  }

  function syncPartPlayStates(currentTime) {
    const ev = selectedSfx();
    const activePid = sfx.activePartId();
    const playingThisEvent = Boolean(ev && sfx.isPlaying() && sfx.activeClipId() === ev.id);

    if (sfxPartsList && ev) {
      const evFrom = ev.from;
      const evSpan = Math.max(0.08, ev.to - ev.from);
      const showPh = playingThisEvent && currentTime !== null && currentTime >= evFrom - 0.02 && currentTime <= ev.to + 0.08;
      const phPct = showPh ? clamp(((currentTime - evFrom) / evSpan) * 100, 0, 100) : 0;
      const parts = ev.parts || [];
      const partById = new Map(parts.map(p => [p.pid, p]));
      const activeSet = new Set(activePartIdsFor(ev));

      for (const row of sfxPartsList.querySelectorAll('.nle-part-row')) {
        const pid = Number(row.dataset.partId);
        const part = partById.get(pid);
        const playingSolo = activePid === pid;
        const soundingInEvent = Boolean(
          playingThisEvent && activePid === null && part && activeSet.has(pid)
          && currentTime !== null && currentTime >= part.from - 0.015 && currentTime <= part.to + 0.02,
        );
        row.classList.toggle('is-playing', playingSolo);
        row.classList.toggle('is-sounding', soundingInEvent);
        const pBtn = row.querySelector('.nle-part-play');
        if (pBtn) {
          pBtn.setAttribute('aria-pressed', String(playingSolo));
          pBtn.textContent = playingSolo ? '■' : '▶';
        }
        const ph = row.querySelector('.nle-part-playhead');
        if (ph) {
          const visibleHere = showPh && (activePid === null || activePid === pid);
          ph.hidden = !visibleHere;
          if (visibleHere) ph.style.left = `${phPct.toFixed(2)}%`;
        }
      }
    }

    if (headersEl && showInlineParts) {
      for (const hRow of headersEl.querySelectorAll('.nle-header-part-row')) {
        hRow.classList.toggle('is-playing', Number(hRow.dataset.partId) === activePid);
      }
    }
  }

  function syncSfxBar() {
    if (!sfxBar) return;
    const ev = selectedSfx();
    sfxBar.hidden = !ev;
    if (!ev) {
      renderedPartsEventId = null;
      return;
    }
    const st = sfxStyle(ev);
    const list = sfxList();
    const idx = list.indexOf(ev);
    const parts = ev.parts || [];
    if (sfxDot) sfxDot.style.background = st.dot;
    if (sfxTitle) sfxTitle.textContent = ev.detail ? `${ev.label} · ${ev.detail}` : ev.label;
    const span = Math.max(0.05, ev.to - ev.from);
    if (sfxMeta) {
      const dbStr = ev.gainDb != null ? ` · ${ev.gainDb > 0 ? '+' : ''}${ev.gainDb} dB` : '';
      const partStr = parts.length > 0 ? ` · ${parts.length} 组成音` : '';
      sfxMeta.textContent = `${clock(ev.from, 2)}–${clock(ev.to, 2)} (${span.toFixed(2)}s)${dbStr}${partStr}`;
    }
    if (sfxLayers) {
      const layersText = (ev.layers || []).join(' + ');
      sfxLayers.textContent = layersText || ev.category;
      sfxLayers.title = layersText;
      sfxLayers.hidden = !layersText || (parts.length > 0 && showPartsBreakdown);
    }
    if (sfxPrevBtn) sfxPrevBtn.disabled = idx <= 0;
    if (sfxNextBtn) sfxNextBtn.disabled = idx < 0 || idx >= list.length - 1;
    const auditioningThis = sfx.activeClipId() === ev.id && sfx.activePartId() === null;
    if (sfxReplayBtn) {
      sfxReplayBtn.disabled = !canAuditionSfx();
      sfxReplayBtn.setAttribute('aria-pressed', String(auditioningThis));
      if (auditioningThis) {
        sfxReplayBtn.textContent = '停止试听';
      } else if (isMsFiltered(ev)) {
        sfxReplayBtn.textContent = `试听 ${activePartIdsFor(ev).length}/${parts.length} 层`;
      } else {
        sfxReplayBtn.textContent = hasSfxBank() ? '独奏单条' : '重听音效';
      }
    }
    renderPartsBreakdown(ev);
    syncPartPlayStates(sfx.isPlaying() ? playheadTime : null);
  }

  function ensureVisible(t) {
    if (!viewport || zoom <= 1.01) return;
    const px = timeToX(t);
    const left = viewport.scrollLeft, right = left + viewport.clientWidth;
    if (px < left + 24 || px > right - 24) {
      viewport.scrollLeft = clamp(px - viewport.clientWidth * 0.35, 0, Math.max(0, contentWidth - viewport.clientWidth));
    }
  }

  function focusEvent(ev) {
    if (!ev || !viewport || !duration) return;
    const span = Math.max(0.6, ev.to - ev.from);
    const desiredVisSec = clamp(span * 2.6, 2.2, Math.min(duration, 24));
    const targetZoom = clamp(duration / desiredVisSec, 1, maxZoomFactor());
    zoom = targetZoom < 1.04 ? 1 : targetZoom;
    updateLayout();
    const midX = timeToX((ev.from + ev.to) * 0.5);
    viewport.scrollLeft = clamp(midX - viewport.clientWidth * 0.5, 0, Math.max(0, contentWidth - viewport.clientWidth));
    draw();
  }

  function selectSfx(ev, {audition = true, seekFilm = true} = {}) {
    if (!ev) {
      const hadInline = showInlineParts && selectedSfxId !== null;
      selectedSfxId = null;
      mutedPartIds.clear();
      soloPartIds.clear();
      renderedPartsEventId = null;
      stopSfx();
      if (hadInline) {
        buildLanes();
        updateLayout();
      }
      syncSfxBar();
      draw();
      return;
    }
    const changedEv = selectedSfxId !== ev.id;
    selectedSfxId = ev.id;
    if (changedEv) {
      mutedPartIds.clear();
      soloPartIds.clear();
      renderedPartsEventId = null;
    }
    if (showInlineParts) {
      buildLanes();
      updateLayout();
    }
    ensureVisible(ev.at);
    if (seekFilm) {
      playheadTime = ev.at;
      onSeek?.(ev.at);
    }
    syncSfxBar();
    draw();
    if (audition && canAuditionSfx()) {
      auditionSfxEvent(ev);
    }
  }

  function buildLanes() {
    lanes = [];
    if (!report) { totalHeight = RULER_H; return; }
    const tl = report.timeline || {};
    const chapters = report.chapters || report.acts || [];
    const musicSegs = tl.musicSegments || [];
    const sfxEvents = tl.sfxEvents || [];
    const beats = tl.beats || [];
    const hits = report.hits || [];
    const cards = tl.cards || [];
    const icons = tl.icons || [];

    trackColorMap = new Map();
    let ci = 0;
    for (const seg of musicSegs) {
      if (!trackColorMap.has(seg.track)) trackColorMap.set(seg.track, TRACK_PALETTE[ci++ % TRACK_PALETTE.length]);
    }
    for (const ch of chapters) {
      if (ch.track && !trackColorMap.has(ch.track)) trackColorMap.set(ch.track, TRACK_PALETTE[ci++ % TRACK_PALETTE.length]);
    }

    let y = RULER_H;
    if (chapters.length > 0) {
      lanes.push({id: 'chapters', label: '章节', sub: `${chapters.length} 章`, accent: '#79c0ff', y, h: 26});
      y += 26;
    }
    if (musicSegs.length > 0) {
      const uniqueTracks = new Set(musicSegs.map(s => s.track)).size;
      lanes.push({
        id: 'music', label: '音乐',
        sub: musicSegs.length > 1 ? `${musicSegs.length} 段 / ${uniqueTracks} 曲` : (musicSegs[0]?.name?.slice(0, 8) || '1 曲'),
        accent: '#d7f479', y, h: 42,
      });
      y += 42;
    }
    if (sfxEvents.length > 0 || (tl.sfxWaveform || []).length > 0) {
      const {rowCount} = packSfxRows(sfxEvents);
      const sfxH = sfxLaneHeight(sfxEvents);
      lanes.push({
        id: 'sfx', label: '音效',
        sub: rowCount > 1 ? `${sfxEvents.length} 条 · ${rowCount} 行` : `${sfxEvents.length} 条`,
        accent: '#38bdf8', y, h: sfxH,
        hasSolo: sfx.hasAudio(),
        hasSplit: sfxEvents.some(e => (e.parts || []).length > 0),
      });
      y += sfxH;

      const selEv = selectedSfx();
      if (showInlineParts && selEv && (selEv.parts || []).length > 0) {
        const partsH = sfxPartsLaneHeight(selEv.parts);
        lanes.push({
          id: 'sfxParts',
          label: '组成子轨',
          sub: `${selEv.label} (${selEv.parts.length})`,
          accent: '#2dd4bf',
          y,
          h: partsH,
          parts: selEv.parts,
          parentEv: selEv,
        });
        y += partsH;
      }
    }
    if (beats.length > 0 || (tl.moodSections || []).length > 0) {
      lanes.push({id: 'beats', label: '节拍', sub: `${beats.length} 拍`, accent: '#c395f3', y, h: 26});
      y += 26;
    }
    if (icons.length > 0) {
      lanes.push({id: 'icons', label: '图标', sub: `${icons.length} 枚`, accent: '#5eead4', y, h: 24});
      y += 24;
    }
    lanes.push({
      id: 'fx', label: '特效',
      sub: `${hits.length} 击 · ${cards.length} 卡`,
      accent: '#f5b272', y, h: 34,
    });
    y += 34;
    totalHeight = y;

    if (headersEl) {
      const rows = lanes.map(lane => {
        const el = document.createElement('div');
        el.className = 'nle-track-header' + (lane.id === 'sfxParts' ? ' is-sfx-parts' : '');
        el.style.height = `${lane.h}px`;
        el.style.setProperty('--lane-accent', lane.accent);

        if (lane.id === 'sfxParts' && lane.parts?.length) {
          const listWrap = document.createElement('div');
          listWrap.className = 'nle-header-parts-list';
          for (const p of lane.parts) {
            const pst = partRoleStyle(p.role);
            const pRow = document.createElement('div');
            pRow.className = 'nle-header-part-row';
            pRow.dataset.partId = String(p.pid);
            pRow.title = `点击独立试听：${p.label} (${p.tag})`;
            const dot = document.createElement('span');
            dot.className = 'nle-header-part-dot';
            dot.style.background = pst.border;
            const txt = document.createElement('span');
            txt.textContent = p.label || p.tag;
            pRow.append(dot, txt);
            pRow.addEventListener('click', () => auditionSfxPart(lane.parentEv, p));
            listWrap.append(pRow);
          }
          el.append(listWrap);
          return el;
        }

        const top = document.createElement('div');
        top.className = 'nle-track-top';
        const title = document.createElement('span');
        title.className = 'nle-track-name';
        title.textContent = lane.label;
        top.append(title);

        if (lane.hasSolo || lane.hasSplit) {
          const btns = document.createElement('span');
          btns.className = 'nle-track-btns';
          if (lane.hasSplit) {
            const splitBtn = document.createElement('button');
            splitBtn.type = 'button';
            splitBtn.className = 'nle-split-btn';
            splitBtn.setAttribute('aria-pressed', String(showInlineParts));
            splitBtn.title = '在主时间轴内联展开当前选中音效的各组成音子轨';
            splitBtn.textContent = '拆层';
            splitBtn.addEventListener('click', () => {
              showInlineParts = !showInlineParts;
              buildLanes();
              updateLayout();
              syncPartPlayStates(sfx.isPlaying() ? playheadTime : null);
            });
            btns.append(splitBtn);
          }
          if (lane.hasSolo) {
            const soloBtn = document.createElement('button');
            soloBtn.type = 'button';
            soloBtn.className = 'nle-solo-btn';
            soloBtn.dataset.soloSfx = 'true';
            soloBtn.setAttribute('aria-pressed', String(sfxSoloMode));
            soloBtn.title = '独奏整条音效轨（仅播放全部音效干声，不放 BGM）';
            soloBtn.textContent = 'S';
            soloBtn.addEventListener('click', () => {
              sfxSoloMode = !sfxSoloMode;
              soloBtn.setAttribute('aria-pressed', String(sfxSoloMode));
              if (sfxSoloMode) {
                playSfxRange(playheadTime, duration, null);
              } else {
                stopSfx();
              }
            });
            btns.append(soloBtn);
          }
          top.append(btns);
        }

        const sub = document.createElement('span');
        sub.className = 'nle-track-sub mono';
        sub.textContent = lane.sub;
        el.append(top, sub);
        return el;
      });
      headersEl.replaceChildren(...rows);
      if (viewport) headersEl.scrollTop = viewport.scrollTop;
    }
  }

  function maxZoomFactor() {
    const vw = Math.max(200, viewport?.clientWidth || 600);
    return Math.max(1, Math.min(48, (duration * 180) / vw));
  }

  function updateLayout() {
    if (!viewport || !stage) return;
    const vw = Math.max(200, viewport.clientWidth || 600);
    const minFit = vw;
    const maxPx = Math.max(vw, Math.ceil(duration * 200));
    contentWidth = zoom <= 1.001 ? minFit : Math.min(maxPx, Math.round(vw * zoom));
    stage.style.width = `${contentWidth}px`;
    stage.style.height = `${totalHeight}px`;
    if (zoomLabel) zoomLabel.textContent = zoom <= 1.001 ? '适应' : `${zoom.toFixed(1)}×`;
    if (headersEl) headersEl.scrollTop = viewport.scrollTop;
    updatePlayheadDom();
    draw();
  }

  function timeToX(t) {
    if (!duration || !contentWidth) return 0;
    return clamp(t / duration, 0, 1) * contentWidth;
  }

  function xToTime(x) {
    if (!duration || !contentWidth) return 0;
    return clamp(x / contentWidth, 0, 1) * duration;
  }

  let lastTimeStr = '';
  let lastBtnKey = '';
  function updatePlayheadDom() {
    if (!playheadEl) return;
    const x = timeToX(playheadTime);
    playheadEl.style.transform = `translate3d(${x.toFixed(2)}px, 0, 0)`;
    if (viewport) playheadEl.style.setProperty('--ruler-top', `${Math.max(0, Math.floor(viewport.scrollTop || 0))}px`);
    if (timeEl) {
      const tag = sfx.isPlaying()
        ? (sfx.activePartId() !== null ? ' [单组成音]' : sfx.activeClipId() !== null ? ' [单条音效]' : ' [音效独奏]')
        : '';
      const nextStr = duration ? `${clock(playheadTime, 1)} / ${clock(duration, 1)}${tag}` : '0:00.0 / 0:00.0';
      if (nextStr !== lastTimeStr) {
        lastTimeStr = nextStr;
        timeEl.textContent = nextStr;
      }
    }
    if (playBtn) {
      const active = sfxSoloMode ? sfx.isPlaying() : isPlaying;
      const btnKey = `${sfxSoloMode ? 1 : 0}:${active ? 1 : 0}`;
      if (btnKey !== lastBtnKey) {
        lastBtnKey = btnKey;
        playBtn.setAttribute('aria-pressed', String(active));
        playBtn.textContent = sfxSoloMode ? (active ? '暂停音效' : '播放音效') : (active ? '暂停' : '播放');
      }
    }
  }

  function draw() {
    if (!report || root?.closest('[hidden]')) return;
    drawNleCanvas(canvas, {
      viewport, report, lanes, totalHeight, contentWidth, duration,
      rulerH: RULER_H, trackColorMap,
      selectedSfxId, hoveredSfxId,
      selectedEv: selectedSfx(),
      activePartId: sfx.activePartId(),
      hoveredPartId,
      abIn, abOut, timeToX, xToTime,
    });
  }

  function pointerToStage(event) {
    const rect = stage.getBoundingClientRect();
    return {x: clamp(event.clientX - rect.left, 0, contentWidth), y: event.clientY - rect.top};
  }

  function scrubToEvent(event) {
    if (!duration) return;
    const {x} = pointerToStage(event);
    const t = xToTime(x);
    playheadTime = t;
    isPlaying = false;
    updatePlayheadDom();
    onSeek?.(t);
  }

  stage?.addEventListener('pointerdown', event => {
    if (!event.isPrimary || event.button !== 0 || !duration) return;
    event.preventDefault();
    viewport?.focus({preventScroll: true});
    const {x, y} = pointerToStage(event);
    const scrollTop = viewport?.scrollTop || 0;
    const inStickyRuler = y >= scrollTop && y < scrollTop + RULER_H;
    if (!inStickyRuler) {
      const lane = lanes.find(l => y >= l.y && y < l.y + l.h);
      if (lane?.id === 'sfx') {
        const hitSfx = findSfxAt(sfxList(), x, y, lane, timeToX);
        if (hitSfx) {
          selectSfx(hitSfx, {audition: true, seekFilm: true});
          return;
        }
      } else if (lane?.id === 'sfxParts') {
        const ev = selectedSfx();
        const hitPart = findSfxPartAt(ev, x, y, lane, timeToX);
        if (hitPart) {
          auditionSfxPart(ev, hitPart);
          return;
        }
      }
    }
    stopSfx();
    scrubbing = true;
    stage.setPointerCapture(event.pointerId);
    scrubToEvent(event);
  });

  let hoverRaf = 0;
  let pendingHoverX = 0;
  let pendingHoverY = 0;

  stage?.addEventListener('pointermove', event => {
    if (!duration) return;
    const {x, y} = pointerToStage(event);
    if (scrubbing) scrubToEvent(event);
    pendingHoverX = x;
    pendingHoverY = y;
    if (!hoverRaf) {
      hoverRaf = requestAnimationFrame(() => {
        hoverRaf = 0;
        if (!report || !duration) return;
        const scrollTop = viewport?.scrollTop || 0;
        const inRuler = pendingHoverY >= scrollTop && pendingHoverY < scrollTop + RULER_H;
        const lane = inRuler ? null : lanes.find(l => pendingHoverY >= l.y && pendingHoverY < l.y + l.h);
        const nextHoverSfx = lane?.id === 'sfx'
          ? (findSfxAt(sfxList(), pendingHoverX, pendingHoverY, lane, timeToX)?.id ?? null)
          : null;
        const nextHoverPart = lane?.id === 'sfxParts'
          ? (findSfxPartAt(selectedSfx(), pendingHoverX, pendingHoverY, lane, timeToX)?.pid ?? null)
          : null;
        if (nextHoverSfx !== hoveredSfxId || nextHoverPart !== hoveredPartId) {
          hoveredSfxId = nextHoverSfx;
          hoveredPartId = nextHoverPart;
          draw();
        }
        if (tooltip) {
          const msg = describeHover(pendingHoverX, pendingHoverY, {
            report, lanes, duration, contentWidth,
            selectedEv: selectedSfx(),
            timeToX, xToTime,
          });
          tooltip.textContent = msg;
          tooltip.hidden = !msg;
        }
      });
    }
  });

  function endScrub(event) {
    if (!scrubbing) return;
    scrubbing = false;
    try { stage.releasePointerCapture(event.pointerId); } catch {}
  }
  stage?.addEventListener('pointerup', endScrub);
  stage?.addEventListener('pointercancel', endScrub);
  stage?.addEventListener('pointerleave', () => {
    if (hoverRaf) { cancelAnimationFrame(hoverRaf); hoverRaf = 0; }
    if (hoveredSfxId !== null || hoveredPartId !== null) {
      hoveredSfxId = null;
      hoveredPartId = null;
      draw();
    }
    if (!scrubbing && tooltip) tooltip.hidden = true;
  });

  viewport?.addEventListener('keydown', event => {
    const ev = selectedSfx();
    if (!ev) return;
    const list = sfxList();
    const idx = list.indexOf(ev);
    if (event.key === 'ArrowLeft' && idx > 0) {
      event.preventDefault();
      selectSfx(list[idx - 1]);
    } else if (event.key === 'ArrowRight' && idx >= 0 && idx < list.length - 1) {
      event.preventDefault();
      selectSfx(list[idx + 1]);
    } else if (event.key === ' ') {
      event.preventDefault();
      if (sfx.activeClipId() === ev.id) stopSfx();
      else auditionSfxEvent(ev);
    } else if (event.key === 'Escape') {
      event.preventDefault();
      selectSfx(null);
    }
  });

  sfxPrevBtn?.addEventListener('click', () => {
    const list = sfxList();
    const idx = list.findIndex(e => e.id === selectedSfxId);
    if (idx > 0) selectSfx(list[idx - 1]);
  });
  sfxNextBtn?.addEventListener('click', () => {
    const list = sfxList();
    const idx = list.findIndex(e => e.id === selectedSfxId);
    if (idx >= 0 && idx < list.length - 1) selectSfx(list[idx + 1]);
  });
  sfxReplayBtn?.addEventListener('click', () => {
    const ev = selectedSfx();
    if (!ev) return;
    if (sfx.activeClipId() === ev.id && sfx.activePartId() === null) stopSfx();
    else auditionSfxEvent(ev);
  });
  sfxFocusBtn?.addEventListener('click', () => {
    const ev = selectedSfx();
    if (ev) focusEvent(ev);
  });
  sfxMixBtn?.addEventListener('click', () => {
    const ev = selectedSfx();
    if (!ev) return;
    stopSfx();
    sfxSoloMode = false;
    const soloBtn = headersEl?.querySelector('[data-solo-sfx]');
    if (soloBtn) soloBtn.setAttribute('aria-pressed', 'false');
    const startAt = Math.max(0, ev.from - 0.45);
    onPlayFrom?.(startAt);
  });
  sfxPartsToggleBtn?.addEventListener('click', () => {
    showPartsBreakdown = !showPartsBreakdown;
    syncSfxBar();
    updateLayout();
  });
  sfxResetMsBtn?.addEventListener('click', () => {
    mutedPartIds.clear();
    soloPartIds.clear();
    syncSfxBar();
    const ev = selectedSfx();
    if (ev && sfx.activeClipId() === ev.id && sfx.activePartId() === null) auditionSfxEvent(ev);
  });
  sfxCloseBtn?.addEventListener('click', () => selectSfx(null));

  viewport?.addEventListener('scroll', () => {
    if (headersEl) headersEl.scrollTop = viewport.scrollTop;
    if (playheadEl) playheadEl.style.setProperty('--ruler-top', `${Math.max(0, Math.floor(viewport.scrollTop || 0))}px`);
    draw();
  }, {passive: true});

  headersEl?.addEventListener('wheel', event => {
    if (!viewport || !event.deltaY) return;
    const maxV = Math.max(0, viewport.scrollHeight - viewport.clientHeight);
    if (maxV <= 0) return;
    const nextV = clamp(viewport.scrollTop + event.deltaY, 0, maxV);
    if (nextV !== viewport.scrollTop) {
      event.preventDefault();
      viewport.scrollTop = nextV;
    }
  }, {passive: false});

  viewport?.addEventListener('wheel', event => {
    if (!duration) return;
    if (event.ctrlKey || event.metaKey) {
      event.preventDefault();
      const factor = event.deltaY < 0 ? 1.28 : 0.78;
      setZoom(zoom * factor, event.clientX);
      return;
    }
    if (event.deltaX || !event.deltaY) return;
    const scale = event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? viewport.clientWidth : 1;
    const maxV = Math.max(0, viewport.scrollHeight - viewport.clientHeight);
    if (!event.shiftKey && maxV > 1) {
      const nextV = clamp(viewport.scrollTop + event.deltaY * scale, 0, maxV);
      if (nextV !== viewport.scrollTop) {
        return; // Let native vertical scroll handle multi-row lanes smoothly.
      }
    }
    const maxScroll = Math.max(0, viewport.scrollWidth - viewport.clientWidth);
    if (maxScroll <= 0) return;
    const next = clamp(viewport.scrollLeft + event.deltaY * scale, 0, maxScroll);
    if (next === viewport.scrollLeft) return;
    event.preventDefault();
    viewport.scrollLeft = next;
  }, {passive: false});

  function setZoom(nextZoom, anchorClientX = null) {
    const prevWidth = contentWidth || viewport.clientWidth || 1;
    const rect = viewport.getBoundingClientRect();
    const localX = anchorClientX !== null ? clamp(anchorClientX - rect.left, 0, rect.width) : rect.width / 2;
    const anchorTime = xToTime(viewport.scrollLeft + localX);
    zoom = clamp(nextZoom, 1, maxZoomFactor());
    if (zoom < 1.04) zoom = 1;
    updateLayout();
    if (contentWidth !== prevWidth && duration > 0) {
      const nextScroll = clamp(timeToX(anchorTime) - localX, 0, Math.max(0, contentWidth - viewport.clientWidth));
      viewport.scrollLeft = nextScroll;
      draw();
    }
  }

  function jumpMarkers() {
    const chs = report?.chapters || report?.acts || [];
    if (chs.length >= 2) return chs.map(c => c.t0).sort((a, b) => a - b);
    const hits = (report?.hits || []).filter(h => (h.tier || 2) >= 3).map(h => h.at);
    return hits.sort((a, b) => a - b);
  }

  function syncAbButtons() {
    abInBtn?.setAttribute('aria-pressed', String(abIn !== null));
    abOutBtn?.setAttribute('aria-pressed', String(abOut !== null));
    if (abInBtn) abInBtn.title = abIn !== null ? `区间起点 A：${clock(abIn, 1)}（I）` : '设区间起点 A（I）';
    if (abOutBtn) abOutBtn.title = abOut !== null ? `区间终点 B：${clock(abOut, 1)}（O）` : '设区间终点 B（O）';
    if (abClearBtn) abClearBtn.hidden = abIn === null && abOut === null;
  }

  function emitLoopRange() {
    if (abIn !== null && abOut !== null && abOut - abIn >= 0.1) {
      onLoopRangeChange?.(abIn, abOut);
    } else {
      onLoopRangeChange?.(null, null);
    }
    syncAbButtons();
    draw();
  }

  function setAbIn() {
    if (!duration) return;
    abIn = clamp(playheadTime, 0, Math.max(0, duration - 0.1));
    if (abOut !== null && abOut <= abIn + 0.1) abOut = null;
    emitLoopRange();
  }

  function setAbOut() {
    if (!duration) return;
    const t = clamp(playheadTime, 0.1, duration);
    if (abIn === null) abIn = 0;
    if (t <= abIn + 0.1) {
      abOut = abIn;
      abIn = t;
    } else {
      abOut = t;
    }
    emitLoopRange();
  }

  function clearAb() {
    abIn = null;
    abOut = null;
    emitLoopRange();
  }

  function syncTransportState(st) {
    if (!st) return;
    const rate = st.rate ?? 1;
    const loop = Boolean(st.loop);
    const muted = Boolean(st.muted);
    const vol = st.volume ?? 1;
    const hasAudio = st.hasAudio !== false;
    const key = `${rate}:${loop ? 1 : 0}:${muted ? 1 : 0}:${Math.round(vol * 100)}:${hasAudio ? 1 : 0}`;
    if (key === lastTransportKey) return;
    lastTransportKey = key;
    if (rateSelect) {
      const val = String(rate);
      if ([...rateSelect.options].some(o => o.value === val)) rateSelect.value = val;
    }
    if (loopBtn) loopBtn.setAttribute('aria-pressed', String(loop));
    if (volGroup) volGroup.hidden = !hasAudio;
    const effPct = muted ? 0 : Math.round(vol * 100);
    if (volumeSlider) volumeSlider.value = String(effPct);
    if (muteBtn) {
      muteBtn.setAttribute('aria-pressed', String(muted || effPct === 0));
      muteBtn.innerHTML = muted || effPct === 0 ? VOL_ICONS.mute : effPct < 50 ? VOL_ICONS.low : VOL_ICONS.high;
      muteBtn.title = muted || effPct === 0 ? '取消静音（M）' : `静音（M）· ${effPct}%`;
    }
  }

  startBtn?.addEventListener('click', () => { stopSfx(); onSeek?.(0); });
  prevMarkerBtn?.addEventListener('click', () => {
    stopSfx();
    const list = jumpMarkers();
    const prev = [...list].reverse().find(t => t < playheadTime - 0.8);
    onSeek?.(prev ?? 0);
  });
  nextMarkerBtn?.addEventListener('click', () => {
    stopSfx();
    const list = jumpMarkers();
    const next = list.find(t => t > playheadTime + 0.4);
    onSeek?.(next ?? duration);
  });
  stepBackBtn?.addEventListener('click', () => { stopSfx(); onStepFrame?.(-1); });
  stepFwdBtn?.addEventListener('click', () => { stopSfx(); onStepFrame?.(1); });
  rateSelect?.addEventListener('change', () => onRateChange?.(Number(rateSelect.value)));
  loopBtn?.addEventListener('click', () => {
    const next = loopBtn.getAttribute('aria-pressed') !== 'true';
    onLoopChange?.(next);
  });
  abInBtn?.addEventListener('click', setAbIn);
  abOutBtn?.addEventListener('click', setAbOut);
  abClearBtn?.addEventListener('click', clearAb);
  muteBtn?.addEventListener('click', () => {
    const next = muteBtn.getAttribute('aria-pressed') !== 'true';
    onMuteChange?.(next);
  });
  volumeSlider?.addEventListener('input', () => {
    onVolumeChange?.(clamp(volumeSlider.valueAsNumber / 100, 0, 1));
  });
  if (muteBtn) muteBtn.innerHTML = VOL_ICONS.high;

  zoomInBtn?.addEventListener('click', () => setZoom(zoom * 1.5));
  zoomOutBtn?.addEventListener('click', () => setZoom(zoom / 1.5));
  zoomFitBtn?.addEventListener('click', () => setZoom(1));
  playBtn?.addEventListener('click', () => {
    if (sfxSoloMode && sfx.hasAudio()) {
      if (sfx.isPlaying()) stopSfx();
      else { playSfxRange(playheadTime >= duration - 0.05 ? 0 : playheadTime, duration, null); wakeSync(); }
      return;
    }
    stopSfx();
    onTogglePlay?.();
    wakeSync();
  });

  function followPlayhead() {
    if (zoom <= 1.01 || !viewport) return;
    const px = timeToX(playheadTime);
    const left = viewport.scrollLeft, right = left + viewport.clientWidth;
    if (px > right - 32 || px < left) {
      viewport.scrollLeft = clamp(px - viewport.clientWidth * 0.25, 0, Math.max(0, contentWidth - viewport.clientWidth));
    }
  }

  let idleFrames = 0;

  function wakeSync() {
    idleFrames = 0;
    if (!report || root.hidden || document.hidden) return;
    if (!rafId) rafId = requestAnimationFrame(tickSync);
  }

  function tickSync() {
    rafId = 0;
    if (!report || root.hidden || document.hidden) return;
    if (scrubbing) {
      rafId = requestAnimationFrame(tickSync);
      return;
    }
    const sfxPoll = sfx.poll();
    if (sfxPoll) {
      idleFrames = 0;
      if (!sfxPoll.pending && !sfxPoll.ended) {
        playheadTime = clamp(sfxPoll.time, 0, duration);
        updatePlayheadDom();
        syncPartPlayStates(playheadTime);
        if (sfxPoll.isFullTrack) followPlayhead();
      }
      if (!sfxPoll.ended) rafId = requestAnimationFrame(tickSync);
      return;
    }
    const st = getPlaybackState?.();
    if (!st) {
      if (++idleFrames < 4) rafId = requestAnimationFrame(tickSync);
      return;
    }
    syncTransportState(st);
    const changed = Math.abs(st.time - playheadTime) > 0.008 || st.playing !== isPlaying;
    if (changed) {
      idleFrames = 0;
      const prevPlaying = isPlaying;
      playheadTime = clamp(st.time || 0, 0, duration);
      isPlaying = Boolean(st.playing);
      if (isPlaying !== prevPlaying) onPlayStateChange?.(isPlaying);
      updatePlayheadDom();
      if (isPlaying) followPlayhead();
    } else if (!st.playing) {
      idleFrames++;
    } else {
      idleFrames = 0;
    }
    if (st.playing || idleFrames < 4) {
      rafId = requestAnimationFrame(tickSync);
    }
  }

  if (viewport) new ResizeObserver(updateLayout).observe(viewport);

  function setFilm(nextReport, baseUrl = '') {
    report = nextReport || null;
    resultBaseUrl = baseUrl || '';
    const sfxFile = report?.timeline?.sfxAudio;
    sfx.load(sfxFile && resultBaseUrl ? `${resultBaseUrl}${sfxFile}` : null);
    duration = Number(report?.timeline?.duration || report?.length || 0);
    playheadTime = 0;
    isPlaying = false;
    selectedSfxId = null;
    hoveredSfxId = null;
    hoveredPartId = null;
    sfxSoloMode = false;
    mutedPartIds.clear();
    soloPartIds.clear();
    renderedPartsEventId = null;
    abIn = null;
    abOut = null;
    lastTransportKey = '';
    zoom = 1;
    if (tooltip) tooltip.hidden = true;
    syncAbButtons();
    buildLanes();
    syncSfxBar();
    updateLayout();
    if (viewport) {
      viewport.scrollLeft = 0;
      viewport.scrollTop = 0;
    }
    if (report) wakeSync();
    else if (rafId) { cancelAnimationFrame(rafId); rafId = 0; }
  }

  function setTime(t) {
    playheadTime = clamp(t, 0, duration);
    updatePlayheadDom();
    wakeSync();
  }

  return {
    setFilm, setTime, stopSfx, refresh: () => { updateLayout(); wakeSync(); },
    wake: wakeSync,
    syncTransportState, setAbIn, setAbOut, clearAb,
    hasSelectedSfx: () => selectedSfxId !== null,
  };
}

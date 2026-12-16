// Pure Canvas2D lane renderer & 2D hit-testing for the Rhythm Chart workbench NLE timeline.
import {CAM_LABELS, TRACK_PALETTE, clamp, clock, fmtShort, roundRectPath} from './shared.js';

export {TRACK_PALETTE, fmtShort};

export const PART_ROLE_STYLES = {
  pre:       {label: '前奏气流', fill: '#123938', border: '#2dd4bf', wave: '#5eead4', text: '#ccfbf1'},
  transient: {label: '瞬态质感', fill: '#453112', border: '#fbbf24', wave: '#fcd34d', text: '#fef3c7'},
  body:      {label: '打击主体', fill: '#163649', border: '#38bdf8', wave: '#7dd3fc', text: '#e0f2fe'},
  sub:       {label: '低频重音', fill: '#361f4d', border: '#c084fc', wave: '#d8b4fe', text: '#f3e8ff'},
  tail:      {label: '和声余韵', fill: '#471d34', border: '#f472b6', wave: '#f9a8d4', text: '#fce7f3'},
};

const SFX_STYLES = {
  seam:     {fill: '#4a3312', border: '#f5b272', dot: '#f5b272', text: '#ffecd1'},
  drop:     {fill: '#3a1f52', border: '#c395f3', dot: '#c395f3', text: '#f3e7ff'},
  goal:     {fill: '#3d2854', border: '#d8b4fe', dot: '#d8b4fe', text: '#f5ecff'},
  cascade:  {fill: '#4b2a14', border: '#fb923c', dot: '#fb923c', text: '#ffedd5'},
  riser:    {fill: '#133c3b', border: '#2dd4bf', dot: '#2dd4bf', text: '#ccfbf1'},
  event:    {fill: '#16374b', border: '#38bdf8', dot: '#38bdf8', text: '#e0f2fe'},
  impactUp: {fill: '#16394c', border: '#38bdf8', dot: '#38bdf8', text: '#e0f2fe'},
  impactDn: {fill: '#4a1d24', border: '#f87171', dot: '#f87171', text: '#fee2e2'},
  era:      {fill: '#22303c', border: '#7aa2bd', dot: '#7aa2bd', text: '#dceaf4'},
  pulse:    {fill: '#1e272e', border: '#607585', dot: '#7c93a6', text: '#cbd5e1'},
};

const MOOD_COLORS = {
  calm: 'rgba(121, 192, 255, 0.14)',
  buildup: 'rgba(245, 178, 114, 0.18)',
  climax: 'rgba(195, 149, 243, 0.22)',
  breakdown: 'rgba(244, 143, 177, 0.15)',
  outro: 'rgba(148, 163, 184, 0.14)',
};

const MOOD_LABELS = {calm: '铺垫', buildup: '蓄力', climax: '燃点', breakdown: '喘息', outro: '尾声'};
const SEAM_LABELS = {ignite: '蓄力引爆', aftermath: '崩盘余震', pivot: '转折切段', bridge: '桥接切段', rewind: '倒带回撤', cut: '直切'};
const HIT_COLORS = {4: '#ff6b72', 3: '#f5b272', 2: '#d7f479', 1: '#8ca098'};

export const SFX_SUBROW_H = 22;
export const SFX_PAD_Y = 4;
export const PART_SUBROW_H = 19;
export const PART_PAD_Y = 3;

export function sfxStyle(ev) {
  if (!ev) return SFX_STYLES.impactUp;
  if (ev.category === 'impact') return ev.dir === 'down' ? SFX_STYLES.impactDn : SFX_STYLES.impactUp;
  return SFX_STYLES[ev.category] || SFX_STYLES.impactUp;
}

export function partRoleStyle(role) {
  return PART_ROLE_STYLES[role] || PART_ROLE_STYLES.body;
}

const sfxPackCache = new WeakMap();
const lastNleDrawKey = new WeakMap();

export function packSfxRows(events) {
  if (!events || !events.length) return {rowCount: 1, rowOf: new Map()};
  let cached = sfxPackCache.get(events);
  if (cached) return cached;
  const order = [...events].sort(
    (a, b) => (a.from - b.from) || ((b.tier || 1) - (a.tier || 1)) || (a.at - b.at),
  );
  const rowEnds = [];
  const rowOf = new Map();
  const minSpan = 0.16;
  const pad = 0.025;
  for (const ev of order) {
    const s = ev.from;
    const e = Math.max(ev.to, ev.from + minSpan);
    let placed = -1;
    for (let r = 0; r < rowEnds.length; r++) {
      if (s >= rowEnds[r] + pad) {
        placed = r;
        rowEnds[r] = e;
        break;
      }
    }
    if (placed === -1) {
      placed = rowEnds.length;
      rowEnds.push(e);
    }
    rowOf.set(ev.id, placed);
  }
  cached = {rowCount: Math.max(1, rowEnds.length), rowOf};
  sfxPackCache.set(events, cached);
  return cached;
}

export function sfxLaneHeight(events) {
  const {rowCount} = packSfxRows(events);
  return Math.max(38, SFX_PAD_Y * 2 + rowCount * SFX_SUBROW_H);
}

export function sfxPartsLaneHeight(parts) {
  const count = parts?.length || 0;
  if (!count) return 0;
  return PART_PAD_Y * 2 + count * PART_SUBROW_H;
}

function drawWaveformBars(ctx, wave, startX, endX, midY, maxHalf, contentWidth, color, alpha, minAmp = 0) {
  if (!wave.length || endX <= startX) return;
  ctx.fillStyle = color;
  ctx.globalAlpha = alpha;
  ctx.beginPath();
  const barStep = 2;
  for (let px = Math.floor(startX / barStep) * barStep; px < endX; px += barStep) {
    const frac = clamp(px / contentWidth, 0, 0.9999);
    const amp = (wave[Math.floor(frac * wave.length)] || 0) / 100;
    if (amp <= minAmp) continue;
    const half = Math.max(1, amp * maxHalf);
    ctx.rect(px, midY - half, 1.3, half * 2);
  }
  ctx.fill();
  ctx.globalAlpha = 1;
}

function drawChaptersLane(ctx, lane, {report, trackColorMap, timeToX, fromX, toX}) {
  const chapters = report.chapters || report.acts || [];
  const padY = 3, bh = lane.h - padY * 2;
  for (const ch of chapters) {
    const x0 = timeToX(ch.t0), x1 = timeToX(ch.t1);
    if (x1 < fromX || x0 > toX) continue;
    const w = Math.max(2, x1 - x0 - 2);
    const pal = trackColorMap.get(ch.track) || TRACK_PALETTE[ch.index % TRACK_PALETTE.length];
    ctx.save();
    roundRectPath(ctx, x0 + 1, lane.y + padY, w, bh, 4);
    ctx.fillStyle = '#1b232a';
    ctx.fill();
    ctx.strokeStyle = pal.border;
    ctx.globalAlpha = 0.72;
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.globalAlpha = 1;
    ctx.fillStyle = pal.border;
    ctx.fillRect(x0 + 1, lane.y + padY + 2, 3, bh - 4);
    ctx.beginPath();
    ctx.rect(x0 + 6, lane.y + padY, Math.max(0, w - 8), bh);
    ctx.clip();
    ctx.fillStyle = '#edf2f7';
    ctx.font = '600 10px "PingFang SC", system-ui, sans-serif';
    ctx.textBaseline = 'middle';
    const cam = CAM_LABELS[ch.camera] || ch.camera || '';
    const label = w > 120
      ? `第${ch.index + 1}章 · ${ch.title}${cam ? ` · ${cam}` : ''}`
      : `第${ch.index + 1}章 ${ch.shortTitle || ch.title || ''}`;
    ctx.fillText(label, x0 + 8, lane.y + lane.h / 2);
    ctx.restore();
  }
  for (const seam of report.seams || []) {
    const x = timeToX(seam.t ?? seam.at ?? 0);
    if (x < fromX - 8 || x > toX + 8) continue;
    const cy = lane.y + lane.h / 2;
    ctx.fillStyle = '#ffc94a';
    ctx.beginPath();
    ctx.moveTo(x, cy - 4.5);
    ctx.lineTo(x + 4.5, cy);
    ctx.lineTo(x, cy + 4.5);
    ctx.lineTo(x - 4.5, cy);
    ctx.closePath();
    ctx.fill();
  }
}

function drawMusicLane(ctx, lane, {tl, duration, contentWidth, trackColorMap, timeToX, fromX, toX}) {
  const segs = tl.musicSegments || [];
  const wave = tl.waveform || [];
  const padY = 3, bh = lane.h - padY * 2;
  for (const seg of segs) {
    const x0 = timeToX(seg.t0), x1 = timeToX(seg.t1);
    if (x1 < fromX || x0 > toX) continue;
    const w = Math.max(3, x1 - x0 - 2);
    const pal = trackColorMap.get(seg.track) || TRACK_PALETTE[0];
    ctx.save();
    roundRectPath(ctx, x0 + 1, lane.y + padY, w, bh, 5);
    ctx.fillStyle = pal.fill;
    ctx.fill();
    ctx.strokeStyle = pal.border;
    ctx.lineWidth = 1;
    ctx.stroke();

    roundRectPath(ctx, x0 + 2, lane.y + padY + 1, Math.max(1, w - 2), bh - 2, 4);
    ctx.clip();

    if (wave.length && duration > 0) {
      drawWaveformBars(
        ctx, wave, Math.max(x0 + 2, fromX), Math.min(x0 + w - 1, toX),
        lane.y + padY + 13 + (bh - 14) / 2, (bh - 15) / 2, contentWidth, pal.wave, 0.62,
      );
    }

    ctx.fillStyle = 'rgba(10, 14, 16, 0.56)';
    ctx.fillRect(x0 + 1, lane.y + padY, w, 14);
    ctx.fillStyle = pal.text;
    ctx.font = '600 10px "PingFang SC", system-ui, sans-serif';
    ctx.textBaseline = 'middle';
    const metaParts = [seg.name || seg.track];
    if (seg.srcTo > seg.srcFrom && w > 88) metaParts.push(`${fmtShort(seg.srcFrom)}–${fmtShort(seg.srcTo)}`);
    if (seg.bpm && w > 155) metaParts.push(`${Math.round(seg.bpm)} BPM`);
    if (seg.key && w > 215) metaParts.push(seg.key);
    ctx.fillText(`♪ ${metaParts.join(' · ')}`, x0 + 6, lane.y + padY + 7);
    ctx.restore();
  }
}

function drawOneSfxChip(ctx, ev, rowIdx, lane, {selectedSfxId, hoveredSfxId, timeToX, fromX, toX}) {
  const x0 = timeToX(ev.from), x1 = timeToX(ev.to);
  const minW = ev.tier >= 4 ? 8 : ev.tier >= 3 ? 6 : 5;
  const w = Math.max(minW, x1 - x0 - 1);
  if (x0 + w < fromX || x0 > toX) return;
  const isSelected = ev.id === selectedSfxId;
  const isHovered = ev.id === hoveredSfxId && !isSelected;
  const st = sfxStyle(ev);
  const cy = lane.y + SFX_PAD_Y + rowIdx * SFX_SUBROW_H + 1;
  const ch = SFX_SUBROW_H - 3;

  ctx.save();
  roundRectPath(ctx, x0, cy, w, ch, 3.5);
  ctx.fillStyle = st.fill;
  ctx.globalAlpha = isSelected ? 0.98 : isHovered ? 0.94 : (ev.category === 'pulse' ? 0.78 : 0.88);
  ctx.fill();
  ctx.globalAlpha = 1;
  ctx.strokeStyle = isSelected ? '#f5ffcb' : isHovered ? '#ffffff' : st.border;
  ctx.lineWidth = isSelected ? 1.8 : isHovered ? 1.3 : 0.9;
  ctx.stroke();

  // Internal part onset micro-ticks along the bottom edge so composite SFX read at a glance.
  const parts = ev.parts || [];
  if (parts.length > 1 && w >= 12) {
    for (const p of parts) {
      const px = timeToX(p.from);
      if (px < x0 + 1 || px > x0 + w - 2) continue;
      const pst = partRoleStyle(p.role);
      ctx.fillStyle = pst.border;
      ctx.globalAlpha = 0.85;
      ctx.fillRect(px, cy + ch - 3.5, Math.min(2.5, Math.max(1.2, timeToX(p.to) - px)), 2.5);
    }
    ctx.globalAlpha = 1;
  }

  // Strike anchor marker line.
  const ax = timeToX(ev.at);
  if (ax > x0 + 1 && ax < x0 + w - 1) {
    ctx.fillStyle = isSelected ? '#ffffff' : st.border;
    ctx.globalAlpha = 0.75;
    ctx.fillRect(ax, cy + 1, 1.2, ch - 2);
    ctx.globalAlpha = 1;
  }

  if (w > 24) {
    ctx.beginPath();
    ctx.rect(x0 + 3, cy, Math.max(0, w - 5), ch);
    ctx.clip();
    ctx.fillStyle = isSelected ? '#ffffff' : st.text;
    ctx.font = '600 9.5px "PingFang SC", system-ui, sans-serif';
    ctx.textBaseline = 'middle';
    const partSuffix = parts.length > 1 && w > 64 ? ` (${parts.length})` : '';
    ctx.fillText(`${ev.label}${partSuffix}`, x0 + 4.5, cy + ch / 2 - 0.5);
  }
  ctx.restore();
}

function drawSfxLane(ctx, lane, {tl, duration, contentWidth, selectedSfxId, hoveredSfxId, timeToX, fromX, toX}) {
  const wave = tl.sfxWaveform || [];
  const events = tl.sfxEvents || [];
  const {rowCount, rowOf} = packSfxRows(events);

  // Subtle alternating sub-row bands & horizontal dividers.
  for (let r = 0; r < rowCount; r++) {
    const ry = lane.y + SFX_PAD_Y + r * SFX_SUBROW_H;
    if (r % 2 === 1) {
      ctx.fillStyle = 'rgba(255, 255, 255, 0.018)';
      ctx.fillRect(fromX, ry, toX - fromX, SFX_SUBROW_H);
    }
    if (r > 0) {
      ctx.fillStyle = 'rgba(255, 255, 255, 0.045)';
      ctx.fillRect(fromX, ry, toX - fromX, 1);
    }
  }

  if (wave.length && duration > 0) {
    drawWaveformBars(ctx, wave, fromX, toX, lane.y + lane.h / 2, Math.min(26, (lane.h - 8) / 2), contentWidth, '#38bdf8', 0.14, 0.03);
  }

  const drawArgs = {selectedSfxId, hoveredSfxId, timeToX, fromX, toX};
  let selectedEv = null;
  for (const ev of events) {
    if (ev.id === selectedSfxId) {
      selectedEv = ev;
      continue;
    }
    drawOneSfxChip(ctx, ev, rowOf.get(ev.id) ?? 0, lane, drawArgs);
  }
  if (selectedEv) {
    drawOneSfxChip(ctx, selectedEv, rowOf.get(selectedEv.id) ?? 0, lane, drawArgs);
  }
}

function drawSfxPartsLane(ctx, lane, {selectedEv, activePartId, hoveredPartId, timeToX, fromX, toX}) {
  const parts = selectedEv?.parts || [];
  if (!parts.length) return;

  // Highlight the selected event's full span across the constituent sub-tracks.
  const evX0 = timeToX(selectedEv.from), evX1 = timeToX(selectedEv.to);
  ctx.fillStyle = 'rgba(56, 189, 248, 0.06)';
  ctx.fillRect(evX0, lane.y, Math.max(2, evX1 - evX0), lane.h);

  for (let idx = 0; idx < parts.length; idx++) {
    const p = parts[idx];
    const ry = lane.y + PART_PAD_Y + idx * PART_SUBROW_H;
    if (idx > 0) {
      ctx.fillStyle = 'rgba(255, 255, 255, 0.04)';
      ctx.fillRect(fromX, ry, toX - fromX, 1);
    }
    const x0 = timeToX(p.from), x1 = timeToX(p.to);
    const w = Math.max(6, x1 - x0);
    if (x0 + w < fromX || x0 > toX) continue;
    const pst = partRoleStyle(p.role);
    const isPlaying = p.pid === activePartId;
    const isHovered = p.pid === hoveredPartId && !isPlaying;
    const cy = ry + 1.5;
    const ch = PART_SUBROW_H - 3;

    ctx.save();
    roundRectPath(ctx, x0, cy, w, ch, 3);
    ctx.fillStyle = pst.fill;
    ctx.globalAlpha = isPlaying ? 0.98 : isHovered ? 0.94 : 0.88;
    ctx.fill();
    ctx.globalAlpha = 1;
    ctx.strokeStyle = isPlaying ? '#f5ffcb' : isHovered ? '#ffffff' : pst.border;
    ctx.lineWidth = isPlaying ? 1.6 : isHovered ? 1.2 : 0.9;
    ctx.stroke();

    // Mini waveform inside the part bar when wide enough.
    const pWave = p.wave || [];
    if (pWave.length && w > 18) {
      ctx.fillStyle = pst.wave;
      ctx.globalAlpha = 0.42;
      const midY = cy + ch / 2;
      const maxHalf = (ch - 4) / 2;
      const step = Math.max(2, w / pWave.length);
      ctx.beginPath();
      for (let i = 0; i < pWave.length; i++) {
        const bx = x0 + 2 + (i / pWave.length) * Math.max(1, w - 4);
        const amp = (pWave[i] || 0) / 100;
        const half = Math.max(0.8, amp * maxHalf);
        ctx.rect(bx, midY - half, Math.max(1, step * 0.65), half * 2);
      }
      ctx.fill();
      ctx.globalAlpha = 1;
    }

    if (w > 28) {
      ctx.beginPath();
      ctx.rect(x0 + 3, cy, Math.max(0, w - 5), ch);
      ctx.clip();
      ctx.fillStyle = isPlaying ? '#ffffff' : pst.text;
      ctx.font = '600 9px "PingFang SC", system-ui, sans-serif';
      ctx.textBaseline = 'middle';
      ctx.fillText(p.label || p.tag, x0 + 4, cy + ch / 2);
    }
    ctx.restore();
  }

  // Strike anchor vertical line inside constituent lane.
  const ax = timeToX(selectedEv.at);
  if (ax >= fromX - 2 && ax <= toX + 2) {
    ctx.fillStyle = 'rgba(215, 244, 121, 0.72)';
    ctx.fillRect(ax - 0.5, lane.y, 1, lane.h);
  }
}

function drawBeatsLane(ctx, lane, {tl, timeToX, fromX, toX}) {
  const moods = tl.moodSections || [];
  const beats = tl.beats || [];
  const tps = tl.turningPoints || [];

  for (const m of moods) {
    const x0 = timeToX(m.from), x1 = timeToX(m.to);
    if (x1 < fromX || x0 > toX) continue;
    ctx.fillStyle = MOOD_COLORS[m.mood] || MOOD_COLORS.climax;
    ctx.fillRect(x0, lane.y + 1, Math.max(1, x1 - x0), lane.h - 2);
  }

  const beatAt = b => (Array.isArray(b) ? b[0] : b.at);
  let bStart = 0;
  if (beats.length > 32) {
    let lo = 0, hi = beats.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (timeToX(beatAt(beats[mid])) < fromX - 2) lo = mid + 1;
      else hi = mid;
    }
    bStart = lo;
  }
  for (const [isDown, col, alpha, bw] of [[false, '#d7f479', 0.42, 1], [true, '#f5b272', 0.85, 1.5]]) {
    ctx.fillStyle = col;
    ctx.globalAlpha = alpha;
    ctx.beginPath();
    for (let i = bStart; i < beats.length; i++) {
      const b = beats[i];
      const at = beatAt(b);
      const x = timeToX(at);
      if (x > toX + 2) break;
      const down = Boolean(Array.isArray(b) ? b[1] : (b.down || b.role === 'downbeat'));
      if (down !== isDown) continue;
      if (x < fromX - 2) continue;
      const energy = Array.isArray(b) ? (b[2] ?? 0.6) : (b.energy ?? 0.6);
      const h = (lane.h - 6) * (down ? Math.max(0.58, energy) : Math.max(0.24, energy * 0.55));
      ctx.rect(x, lane.y + lane.h - 3 - h, bw, h);
    }
    ctx.fill();
  }
  ctx.globalAlpha = 1;

  for (const tp of tps) {
    const x = timeToX(tp.at);
    if (x < fromX - 6 || x > toX + 6) continue;
    const isDrop = tp.kind === 'drop';
    ctx.fillStyle = isDrop ? '#c395f3' : tp.kind === 'breakdown' ? '#f48fb1' : '#79c0ff';
    ctx.fillRect(x - 0.75, lane.y + 2, 1.5, lane.h - 4);
    if (isDrop) {
      ctx.beginPath();
      ctx.moveTo(x, lane.y + 2);
      ctx.lineTo(x + 4, lane.y + 6);
      ctx.lineTo(x, lane.y + 10);
      ctx.lineTo(x - 4, lane.y + 6);
      ctx.closePath();
      ctx.fill();
    }
  }
}

function drawIconsLane(ctx, lane, {tl, timeToX, fromX, toX}) {
  const icons = tl.icons || [];
  const padY = 4, bh = lane.h - padY * 2;
  for (const ic of icons) {
    const x0 = timeToX(ic.t), x1 = timeToX(ic.until);
    if (x1 < fromX || x0 > toX) continue;
    const w = Math.max(8, x1 - x0 - 1);
    const accent = ic.color || '#5eead4';
    ctx.save();
    roundRectPath(ctx, x0, lane.y + padY, w, bh, 4);
    ctx.fillStyle = ic.source === 'cue' ? 'rgba(94, 234, 212, 0.28)' : 'rgba(20, 62, 60, 0.78)';
    ctx.fill();
    ctx.strokeStyle = accent;
    ctx.lineWidth = 1;
    ctx.stroke();
    ctx.fillStyle = accent;
    ctx.beginPath();
    ctx.arc(x0 + 5.5, lane.y + lane.h / 2, 2.5, 0, Math.PI * 2);
    ctx.fill();
    if (w > 24 && (ic.title || ic.brand)) {
      ctx.beginPath();
      ctx.rect(x0 + 10, lane.y + padY, Math.max(0, w - 12), bh);
      ctx.clip();
      ctx.fillStyle = '#e6fffb';
      ctx.font = '600 9px "PingFang SC", system-ui, sans-serif';
      ctx.textBaseline = 'middle';
      ctx.fillText(ic.title || ic.brand, x0 + 11, lane.y + lane.h / 2);
    }
    ctx.restore();
  }
}

function drawFxLane(ctx, lane, {report, tl, timeToX, fromX, toX}) {
  const fxCues = tl.fxCues || [];
  const cards = tl.cards || [];
  const combos = tl.combos || [];
  const hits = report.hits || [];

  for (const cue of fxCues) {
    const x0 = timeToX(cue.from), x1 = timeToX(cue.to);
    if (x1 < fromX || x0 > toX) continue;
    ctx.fillStyle = cue.kind === 'danger' ? 'rgba(248, 113, 113, 0.28)'
      : cue.kind === 'mono' ? 'rgba(180, 190, 204, 0.25)'
      : cue.kind === 'approach' ? 'rgba(251, 191, 36, 0.22)'
      : 'rgba(192, 132, 252, 0.24)';
    ctx.fillRect(x0, lane.y + 1, Math.max(3, x1 - x0), lane.h - 2);
  }

  const cardY = lane.y + 3, cardH = 13;
  for (const card of cards) {
    const x0 = timeToX(card.t), x1 = timeToX(card.until);
    if (x1 < fromX || x0 > toX) continue;
    const w = Math.max(5, x1 - x0 - 1);
    ctx.save();
    roundRectPath(ctx, x0, cardY, w, cardH, 3);
    ctx.fillStyle = card.tier >= 4 ? '#4d2329' : '#1b3446';
    ctx.fill();
    ctx.strokeStyle = card.tier >= 4 ? '#ff7b82' : '#67c8ff';
    ctx.lineWidth = 0.9;
    ctx.stroke();
    if (w > 28 && card.title) {
      ctx.beginPath();
      ctx.rect(x0 + 3, cardY, w - 5, cardH);
      ctx.clip();
      ctx.fillStyle = '#eef6ff';
      ctx.font = '500 9px "PingFang SC", system-ui, sans-serif';
      ctx.textBaseline = 'middle';
      ctx.fillText(card.title, x0 + 4, cardY + cardH / 2);
    }
    ctx.restore();
  }

  const comboY = lane.y + 19, comboH = 12;
  for (const c of combos) {
    const x0 = timeToX(c.from), x1 = timeToX(c.to);
    if (x1 < fromX || x0 > toX) continue;
    const w = Math.max(4, x1 - x0);
    ctx.save();
    roundRectPath(ctx, x0, comboY, w, comboH, 3);
    ctx.fillStyle = c.cascade ? 'rgba(245, 178, 114, 0.34)' : 'rgba(215, 244, 121, 0.22)';
    ctx.fill();
    ctx.strokeStyle = c.cascade ? '#f5b272' : '#9ee04e';
    ctx.lineWidth = 0.8;
    ctx.stroke();
    if (w > 22 && c.count >= 2) {
      ctx.fillStyle = c.cascade ? '#ffe5c4' : '#eaffad';
      ctx.font = '600 9px ui-monospace, SFMono-Regular, monospace';
      ctx.textBaseline = 'middle';
      ctx.fillText(`×${c.count}`, x0 + 3, comboY + comboH / 2);
    }
    ctx.restore();
  }

  for (const h of hits) {
    const x = timeToX(h.at);
    if (x < fromX - 3 || x > toX + 3) continue;
    const tier = h.tier || 1;
    const sh = tier >= 4 ? 13 : tier === 3 ? 10 : tier === 2 ? 7 : 5;
    ctx.fillStyle = HIT_COLORS[tier] || HIT_COLORS[1];
    ctx.fillRect(x - (tier >= 3 ? 1 : 0.5), lane.y + lane.h - 2 - sh, tier >= 3 ? 2 : 1, sh);
  }
}

function drawStickyRuler(ctx, {fromX, toX, visW, rulerH, scrollTop, contentWidth, duration, timeToX, xToTime}) {
  const ry = Math.max(0, Math.floor(scrollTop));
  const pxPerSec = contentWidth / Math.max(1e-3, duration);
  ctx.fillStyle = '#111517';
  ctx.fillRect(fromX, ry, visW, rulerH);
  ctx.strokeStyle = '#2d353a';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(fromX, ry + rulerH - 0.5);
  ctx.lineTo(toX, ry + rulerH - 0.5);
  ctx.stroke();

  const majorStep = [0.5, 1, 2, 5, 10, 15, 30, 60].find(s => s * pxPerSec >= 68) || 60;
  const minorStep = majorStep >= 30 ? majorStep / 6 : majorStep >= 10 ? majorStep / 5 : majorStep >= 1 ? majorStep / 2 : majorStep / 5;
  const tMin = Math.max(0, Math.floor(xToTime(fromX) / minorStep) * minorStep);
  const tMax = Math.min(duration, Math.ceil(xToTime(toX) / minorStep) * minorStep);

  ctx.font = '500 10px ui-monospace, SFMono-Regular, monospace';
  ctx.textBaseline = 'top';
  ctx.fillStyle = '#9aa6b2';
  const majorXs = [];
  const minorXs = [];
  for (let t = tMin; t <= tMax + 1e-6; t += minorStep) {
    const x = Math.round(timeToX(t)) + 0.5;
    const isMajor = Math.abs(t / majorStep - Math.round(t / majorStep)) < 1e-3;
    if (isMajor) {
      majorXs.push(x);
      if (x < contentWidth - 26) {
        const lbl = majorStep < 1 ? clock(t, 1) : fmtShort(t);
        ctx.fillText(lbl, x + 4, ry + 4);
      }
    } else {
      minorXs.push(x);
    }
  }
  if (minorXs.length) {
    ctx.strokeStyle = '#2f373d';
    ctx.beginPath();
    for (const x of minorXs) { ctx.moveTo(x, ry + 13); ctx.lineTo(x, ry + rulerH); }
    ctx.stroke();
  }
  if (majorXs.length) {
    ctx.strokeStyle = '#58646e';
    ctx.beginPath();
    for (const x of majorXs) { ctx.moveTo(x, ry + 5); ctx.lineTo(x, ry + rulerH); }
    ctx.stroke();
  }
}

export function drawNleCanvas(canvas, {
  viewport, report, lanes, totalHeight, contentWidth, duration,
  rulerH, trackColorMap, selectedSfxId, hoveredSfxId = null,
  activePartId = null, hoveredPartId = null, selectedEv = null,
  abIn, abOut, timeToX, xToTime,
}) {
  if (!canvas || !viewport || !report || !contentWidth || !totalHeight) return;
  const vw = viewport.clientWidth;
  if (!vw) return;
  const fromX = Math.max(0, Math.floor(viewport.scrollLeft));
  const toX = Math.min(contentWidth, Math.ceil(viewport.scrollLeft + vw));
  const visW = Math.max(1, toX - fromX);
  const scrollTop = Math.max(0, Math.floor(viewport.scrollTop || 0));
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const bw = Math.ceil(visW * dpr), bh = Math.ceil(totalHeight * dpr);
  const prevState = lastNleDrawKey.get(canvas);
  const laneSig = lanes.map(l => `${l.id}:${l.h}`).join(',');
  const drawKey = `${fromX}|${visW}|${scrollTop}|${totalHeight}|${dpr}|${contentWidth}|${selectedSfxId ?? ''}|${hoveredSfxId ?? ''}|${activePartId ?? ''}|${hoveredPartId ?? ''}|${abIn ?? ''}|${abOut ?? ''}|${laneSig}`;
  if (prevState && prevState.report === report && prevState.key === drawKey && canvas.width === bw && canvas.height === bh) {
    return;
  }
  lastNleDrawKey.set(canvas, {report, key: drawKey});

  canvas.style.left = `${fromX}px`;
  canvas.style.width = `${visW}px`;
  canvas.style.height = `${totalHeight}px`;
  if (canvas.width !== bw || canvas.height !== bh) {
    canvas.width = bw;
    canvas.height = bh;
  }

  const ctx = canvas.getContext('2d');
  ctx.setTransform(bw / visW, 0, 0, bh / totalHeight, 0, 0);
  ctx.clearRect(0, 0, visW, totalHeight);
  ctx.translate(-fromX, 0);

  const tl = report.timeline || {};

  // 1. Lane backgrounds & batched horizontal dividers
  for (let i = 0; i < lanes.length; i++) {
    const lane = lanes[i];
    ctx.fillStyle = lane.id === 'sfxParts' ? '#0f161b' : (i % 2 === 0 ? '#13171a' : '#101417');
    ctx.fillRect(fromX, lane.y, visW, lane.h);
  }
  ctx.strokeStyle = '#252c31';
  ctx.beginPath();
  for (const lane of lanes) {
    ctx.moveTo(fromX, lane.y + lane.h - 0.5);
    ctx.lineTo(toX, lane.y + lane.h - 0.5);
  }
  ctx.stroke();

  // 2. Track lanes
  const drawState = {
    report, tl, duration, contentWidth, trackColorMap,
    selectedSfxId, hoveredSfxId, selectedEv, activePartId, hoveredPartId,
    timeToX, fromX, toX,
  };
  for (const lane of lanes) {
    if (lane.id === 'chapters') drawChaptersLane(ctx, lane, drawState);
    else if (lane.id === 'music') drawMusicLane(ctx, lane, drawState);
    else if (lane.id === 'sfx') drawSfxLane(ctx, lane, drawState);
    else if (lane.id === 'sfxParts') drawSfxPartsLane(ctx, lane, drawState);
    else if (lane.id === 'beats') drawBeatsLane(ctx, lane, drawState);
    else if (lane.id === 'icons') drawIconsLane(ctx, lane, drawState);
    else if (lane.id === 'fx') drawFxLane(ctx, lane, drawState);
  }

  // 3. Vertical chapter seam guide lines
  for (const seam of report.seams || []) {
    const x = timeToX(seam.t ?? seam.at ?? 0);
    if (x < fromX - 4 || x > toX + 4) continue;
    ctx.save();
    ctx.strokeStyle = 'rgba(255, 201, 74, 0.52)';
    ctx.lineWidth = 1;
    ctx.setLineDash([3, 3]);
    ctx.beginPath();
    ctx.moveTo(x, rulerH);
    ctx.lineTo(x, totalHeight);
    ctx.stroke();
    ctx.restore();
  }

  // 4. A/B loop region highlight
  if (abIn !== null || abOut !== null) {
    const aT = abIn ?? 0, bT = abOut ?? duration;
    const xA = timeToX(aT), xB = timeToX(bT);
    ctx.save();
    if (abIn !== null && abOut !== null && bT > aT) {
      ctx.fillStyle = 'rgba(56, 189, 248, 0.13)';
      ctx.fillRect(xA, 0, Math.max(1, xB - xA), totalHeight);
      ctx.fillStyle = 'rgba(56, 189, 248, 0.42)';
      ctx.fillRect(xA, scrollTop, Math.max(1, xB - xA), 3);
    }
    ctx.strokeStyle = '#38bdf8';
    ctx.lineWidth = 1.5;
    for (const [set, x] of [[abIn !== null, xA], [abOut !== null, xB]]) {
      if (!set) continue;
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, totalHeight);
      ctx.stroke();
    }
    ctx.restore();
  }

  // 5. Sticky ruler drawn last so vertical scroll keeps timestamps crisp at the top
  drawStickyRuler(ctx, {fromX, toX, visW, rulerH, scrollTop, contentWidth, duration, timeToX, xToTime});
}

export function findSfxAt(events, x, y, lane, timeToX) {
  if (!events || !events.length || !lane) return null;
  const {rowCount, rowOf} = packSfxRows(events);
  const relY = y - lane.y - SFX_PAD_Y;
  const targetRow = clamp(Math.floor(relY / SFX_SUBROW_H), 0, rowCount - 1);

  let best = null;
  for (const ev of events) {
    if ((rowOf.get(ev.id) ?? 0) !== targetRow) continue;
    const x0 = timeToX(ev.from), x1 = timeToX(ev.to);
    const minW = ev.tier >= 4 ? 8 : ev.tier >= 3 ? 6 : 5;
    if (x >= x0 - 3 && x <= Math.max(x0 + minW, x1) + 3) {
      const dist = Math.abs(timeToX(ev.at) - x);
      if (!best || dist < best.dist) best = {ev, dist};
    }
  }
  if (best) return best.ev;

  let nearest = null;
  for (const ev of events) {
    if ((rowOf.get(ev.id) ?? 0) !== targetRow) continue;
    const x0 = timeToX(ev.from), x1 = timeToX(ev.to);
    const cx = clamp(x, x0, Math.max(x0 + 6, x1));
    const d = Math.abs(cx - x);
    if (d <= 8 && (!nearest || d < nearest.d)) nearest = {ev, d};
  }
  return nearest?.ev || null;
}

export function findSfxPartAt(selectedEv, x, y, lane, timeToX) {
  const parts = selectedEv?.parts || [];
  if (!parts.length || !lane) return null;
  const relY = y - lane.y - PART_PAD_Y;
  const idx = Math.floor(relY / PART_SUBROW_H);
  if (idx < 0 || idx >= parts.length) return null;
  const p = parts[idx];
  const x0 = timeToX(p.from), x1 = timeToX(p.to);
  if (x >= x0 - 6 && x <= Math.max(x0 + 8, x1) + 6) return p;
  return null;
}

export function describeHover(x, y, {report, lanes, duration, contentWidth, selectedEv = null, timeToX, xToTime}) {
  if (!report) return '';
  const t = xToTime(x);
  const tl = report.timeline || {};
  const lane = lanes.find(l => y >= l.y && y < l.y + l.h);
  const tStr = clock(t, 1);
  if (!lane) return `时间 ${tStr}`;

  if (lane.id === 'sfx') {
    const ev = findSfxAt(tl.sfxEvents || [], x, y, lane, timeToX);
    if (ev) {
      const partCount = (ev.parts || []).length;
      const dbStr = ev.gainDb != null ? `${ev.gainDb > 0 ? '+' : ''}${ev.gainDb}dB` : '';
      const layerInfo = partCount > 1 ? `${partCount} 个组成音` : ((ev.parts?.[0]?.label || ev.layers?.[0]) ?? '');
      return `点击独奏试听：${ev.label}${ev.detail ? ` (${ev.detail})` : ''} · ${clock(ev.from, 2)}–${clock(ev.to, 2)}${dbStr ? ` · ${dbStr}` : ''}${layerInfo ? ` · ${layerInfo}` : ''}`;
    }
    return `${tStr} · 音效多行轨（互不重叠，点击任意单条独立试听）`;
  }

  if (lane.id === 'sfxParts' && selectedEv) {
    const p = findSfxPartAt(selectedEv, x, y, lane, timeToX);
    if (p) {
      const span = Math.max(0.01, p.to - p.from).toFixed(2);
      const dbStr = p.gainDb != null ? `${p.gainDb > 0 ? '+' : ''}${p.gainDb}dB` : '';
      return `点击单独试听组成音：${p.label} (${p.tag}) · ${clock(p.from, 2)}–${clock(p.to, 2)} (${span}s)${dbStr ? ` · ${dbStr}` : ''}`;
    }
    return `${tStr} · 「${selectedEv.label}」组成音子轨（点击任意音条单独试听）`;
  }

  const pxPerSec = contentWidth / Math.max(1, duration);
  if (lane.id === 'chapters') {
    const seam = (report.seams || []).find(s => Math.abs((s.t ?? s.at ?? -99) - t) * pxPerSec < 8);
    if (seam) {
      const kind = SEAM_LABELS[seam.kind] || SEAM_LABELS[seam.transition] || seam.kind || '切段';
      const seamWord = seam.seam === 'jump' || (seam.fromTrack && seam.fromTrack === seam.toTrack) ? '切段点' : '切歌点';
      return `${tStr} · ${seamWord}（${kind}）`;
    }
    const ch = (report.chapters || report.acts || []).find(c => t >= c.t0 && t <= c.t1);
    if (ch) {
      const cam = CAM_LABELS[ch.camera] || ch.camera || '';
      return `${tStr} · 第${ch.index + 1}章 ${ch.title} · ${ch.fromDate}→${ch.toDate}${cam ? ` · ${cam}` : ''}`;
    }
  }

  if (lane.id === 'music') {
    const seg = (tl.musicSegments || []).find(s => t >= s.t0 && t <= s.t1);
    if (seg) {
      const parts = [`♪ ${seg.name || seg.track}`];
      if (seg.bpm) parts.push(`${Math.round(seg.bpm)} BPM`);
      if (seg.key) parts.push(seg.key);
      parts.push(`片内 ${fmtShort(seg.t0)}–${fmtShort(seg.t1)}`);
      if (seg.srcTo > seg.srcFrom) parts.push(`原曲 ${fmtShort(seg.srcFrom)}–${fmtShort(seg.srcTo)}`);
      if (seg.transition && seg.index > 0) parts.push(`衔接: ${SEAM_LABELS[seg.transition] || seg.transition}`);
      return parts.join(' · ');
    }
  }

  if (lane.id === 'beats') {
    const tp = (tl.turningPoints || []).find(p => Math.abs(p.at - t) * pxPerSec < 8);
    if (tp) return `${clock(tp.at, 1)} · 音乐转折：${tp.label || tp.kind}`;
    const m = (tl.moodSections || []).find(s => t >= s.from && t <= s.to);
    return `${tStr} · 情绪区间：${MOOD_LABELS[m?.mood] || m?.mood || '—'}`;
  }

  if (lane.id === 'icons') {
    const ic = (tl.icons || []).find(c => t >= c.t && t <= c.until);
    if (ic) {
      const meta = [ic.brand || ic.icon, ic.date].filter(Boolean).join(' · ');
      return `${clock(ic.t, 1)}–${clock(ic.until, 1)} · 图标徽章：${ic.title}${meta ? ` (${meta})` : ''}`;
    }
    return `${tStr} · 图标轨（全篇幅叠加图标徽章，点击跳转预览）`;
  }

  if (lane.id === 'fx') {
    const hit = (report.hits || []).reduce((best, h) => {
      const d = Math.abs(h.at - t) * pxPerSec;
      return d < 8 && (!best || d < best.d) ? {h, d} : best;
    }, null);
    if (hit) {
      const h = hit.h;
      return `${clock(h.at, 1)} · T${h.tier} ${h.label}${h.date ? ` (${h.date})` : ''}${h.sub ? ` · ${h.sub}` : ''}`;
    }
    const card = (tl.cards || []).find(c => t >= c.t && t <= c.until);
    if (card) return `${clock(card.t, 1)}–${clock(card.until, 1)} · 事件卡：${card.title}`;
    const combo = (tl.combos || []).find(c => t >= c.from && t <= c.to);
    if (combo) return `${clock(combo.from, 1)}–${clock(combo.to, 1)} · ${combo.cascade ? '级联连击' : '连击'} ×${combo.count}`;
    const fx = (tl.fxCues || []).find(c => t >= c.from && t <= c.to);
    if (fx) return `${clock(fx.from, 1)}–${clock(fx.to, 1)} · 特效：${fx.label}`;
  }

  return `${tStr} · ${lane.label}轨`;
}

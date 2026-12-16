// Shared utilities and constants for the Rhythm Chart workbench UI.

export const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));

export function clock(seconds, precision = 1) {
  const scale = 10 ** precision;
  const ticks = Math.round(Math.max(0, Number(seconds) || 0) * scale);
  return `${Math.floor(ticks / (60 * scale))}:${((ticks % (60 * scale)) / scale).toFixed(precision).padStart(precision ? 3 + precision : 2, '0')}`;
}

export function fmtShort(seconds) {
  return clock(seconds, 0);
}

export const TRACK_PALETTE = [
  {fill: '#1e3a5f', border: '#58a6ff', wave: '#79c0ff', text: '#dbeeff'},
  {fill: '#26381a', border: '#9ee04e', wave: '#d7f479', text: '#ecffbe'},
  {fill: '#473014', border: '#f5b272', wave: '#f8c888', text: '#ffecd1'},
  {fill: '#38204c', border: '#c395f3', wave: '#d8b7fa', text: '#f1e4ff'},
  {fill: '#153b3a', border: '#4fd1c5', wave: '#81e6d9', text: '#d8fffb'},
  {fill: '#4a1d2c', border: '#f48fb1', wave: '#f8b4cc', text: '#ffe2ec'},
];

export const CAM_LABELS = {
  flashback: '爆燃倒叙',
  follow: '近景追击', close: '高压特写', climb: '中景推进', macro: '宏观全景',
  quest: '悬顶回望', horizon: '悬顶回望', pullback: '拉远回望',
  breakout: '主升突破', overview: '史诗全景', ranking: '排名落幕',
};

export const VOL_ICONS = {
  high: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" fill="currentColor"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/></svg>',
  low: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" fill="currentColor"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/></svg>',
  mute: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" fill="currentColor"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/></svg>',
};

export function roundRectPath(ctx, x, y, w, h, r) {
  const rr = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + rr, y);
  ctx.arcTo(x + w, y, x + w, y + h, rr);
  ctx.arcTo(x + w, y + h, x, y + h, rr);
  ctx.arcTo(x, y + h, x, y, rr);
  ctx.arcTo(x, y, x + w, y, rr);
  ctx.closePath();
}

// Sample-accurate Web Audio SFX stem & isolated clip/part player with HTMLAudioElement fallback.
import {clamp} from './shared.js';

export function createSfxPlayer({onStart, onStop, onClipEnd} = {}) {
  const audio = new Audio();
  audio.preload = 'auto';

  let audioCtx = null;
  let buffer = null;
  let bufferUrl = null;
  let bufferPromise = null;
  let sourceNode = null;
  let ctxStart = 0;
  let seekPending = false;

  const clipCache = new Map();
  const MAX_CLIP_CACHE = 64;

  let url = null;
  let playing = false;
  let range = null; // {start, end, clipId, partId, mode: 'buffer'|'clip'|'audio', clipDur}
  let revision = 0;

  function ensureAudioCtx() {
    if (!audioCtx) {
      const Ctx = window.AudioContext || window.webkitAudioContext;
      if (Ctx) audioCtx = new Ctx();
    }
    return audioCtx;
  }

  function preloadBuffer(nextUrl) {
    buffer = null;
    bufferUrl = nextUrl;
    bufferPromise = null;
    if (!nextUrl) return;
    const ctx = ensureAudioCtx();
    if (!ctx) return;
    bufferPromise = fetch(nextUrl)
      .then(res => (res.ok ? res.arrayBuffer() : null))
      .then(buf => (buf ? ctx.decodeAudioData(buf) : null))
      .then(decoded => {
        if (bufferUrl === nextUrl && decoded) buffer = decoded;
        return decoded;
      })
      .catch(() => null);
  }

  function cacheClip(clipUrl, decoded) {
    if (clipCache.has(clipUrl)) clipCache.delete(clipUrl);
    clipCache.set(clipUrl, decoded);
    while (clipCache.size > MAX_CLIP_CACHE) {
      const oldest = clipCache.keys().next().value;
      clipCache.delete(oldest);
    }
  }

  async function fetchClipBuffer(clipUrl, ctx) {
    if (clipCache.has(clipUrl)) {
      const hit = clipCache.get(clipUrl);
      clipCache.delete(clipUrl);
      clipCache.set(clipUrl, hit);
      return hit;
    }
    const res = await fetch(clipUrl);
    if (!res.ok) return null;
    const raw = await res.arrayBuffer();
    const decoded = await ctx.decodeAudioData(raw);
    if (decoded) cacheClip(clipUrl, decoded);
    return decoded;
  }

  function stopPlaybackOnly() {
    seekPending = false;
    if (sourceNode) {
      const node = sourceNode;
      sourceNode = null;
      node.onended = null;
      try { node.stop(); } catch {}
      try { node.disconnect(); } catch {}
    }
    if (!audio.paused) audio.pause();
  }

  function stop() {
    ++revision;
    playing = false;
    range = null;
    stopPlaybackOnly();
    onStop?.();
  }

  function finishClip(clipId, partId = null) {
    stop();
    if (clipId !== null || partId !== null) onClipEnd?.(clipId, partId);
  }

  function waitAudioSeek(targetTime, rev) {
    return new Promise(resolve => {
      if (Math.abs(audio.currentTime - targetTime) < 0.03 && !audio.seeking) {
        resolve(true);
        return;
      }
      let settled = false;
      const done = ok => {
        if (settled) return;
        settled = true;
        audio.removeEventListener('seeked', onSeeked);
        audio.removeEventListener('error', onError);
        clearTimeout(timer);
        resolve(ok);
      };
      const onSeeked = () => done(rev === revision);
      const onError = () => done(false);
      const timer = setTimeout(() => done(rev === revision), 800);
      audio.addEventListener('seeked', onSeeked, {once: true});
      audio.addEventListener('error', onError, {once: true});
      try { audio.currentTime = targetTime; } catch { done(false); }
    });
  }

  async function playClipUrl(clipUrl, {start = 0, end = null, clipId = null, partId = null} = {}) {
    if (!clipUrl) return false;
    const rev = ++revision;
    stopPlaybackOnly();
    const from = Math.max(0, Number(start) || 0);
    const estEnd = end !== null ? Math.max(from + 0.05, Number(end) || from + 0.1) : from + 1.0;
    playing = true;
    range = {start: from, end: estEnd, clipId, partId, mode: 'clip', clipDur: estEnd - from};
    onStart?.(from, clipId, partId);

    const ctx = ensureAudioCtx();
    if (ctx) {
      try {
        if (ctx.state === 'suspended') await ctx.resume();
        if (rev !== revision) return false;
        const decoded = await fetchClipBuffer(clipUrl, ctx);
        if (rev !== revision) return false;
        if (decoded) {
          const playDur = Math.max(0.03, decoded.duration);
          const src = ctx.createBufferSource();
          src.buffer = decoded;
          src.connect(ctx.destination);
          sourceNode = src;
          ctxStart = ctx.currentTime;
          range = {
            start: from,
            end: from + playDur,
            clipId,
            partId,
            mode: 'clip',
            clipDur: playDur,
          };
          src.onended = () => {
            if (rev !== revision || sourceNode !== src) return;
            finishClip(clipId, partId);
          };
          src.start(0, 0, playDur);
          return true;
        }
      } catch {
        if (rev !== revision) return false;
        stopPlaybackOnly();
      }
    }

    if (rev === revision) stop();
    return false;
  }

  async function playRange(start, end, clipId, duration) {
    if (!url) return;
    const rev = ++revision;
    stopPlaybackOnly();
    const from = clamp(start, 0, Math.max(0, duration - 0.02));
    const to = end !== null ? clamp(end, from + 0.05, duration) : duration;
    playing = true;
    range = {start: from, end: to, clipId, partId: null, mode: 'buffer', clipDur: to - from};
    onStart?.(from, clipId, null);

    if (!buffer && bufferPromise) {
      await Promise.race([bufferPromise, new Promise(r => setTimeout(r, 350))]);
      if (rev !== revision) return;
    }
    const ctx = ensureAudioCtx();
    if (buffer && ctx) {
      try {
        if (ctx.state === 'suspended') await ctx.resume();
        if (rev !== revision) return;
        const maxDur = Math.max(0.02, buffer.duration - from);
        const playDur = Math.min(maxDur, Math.max(0.05, to - from));
        const src = ctx.createBufferSource();
        src.buffer = buffer;
        src.connect(ctx.destination);
        sourceNode = src;
        ctxStart = ctx.currentTime;
        range = {start: from, end: from + playDur, clipId, partId: null, mode: 'buffer', clipDur: playDur};
        src.onended = () => {
          if (rev !== revision || sourceNode !== src) return;
          finishClip(clipId, null);
        };
        src.start(0, from, playDur);
        return;
      } catch {
        if (rev !== revision) return;
        stopPlaybackOnly();
      }
    }

    range = {start: from, end: to, clipId, partId: null, mode: 'audio', clipDur: to - from};
    seekPending = true;
    try {
      const targetHref = new URL(url, location.href).href;
      if (audio.src !== targetHref) {
        audio.src = url;
        audio.load();
      }
      if (audio.readyState < 1) {
        await new Promise(resolve => {
          const timer = setTimeout(resolve, 1500);
          audio.addEventListener('loadedmetadata', () => { clearTimeout(timer); resolve(); }, {once: true});
          audio.addEventListener('error', () => { clearTimeout(timer); resolve(); }, {once: true});
        });
        if (rev !== revision) return;
      }
      const ok = await waitAudioSeek(from, rev);
      if (!ok || rev !== revision) return;
      seekPending = false;
      await audio.play();
      if (rev !== revision) { audio.pause(); return; }
    } catch {
      if (rev === revision) stop();
    }
  }

  function poll() {
    if (!playing || !range) return null;
    if (range.mode === 'clip' || range.mode === 'buffer') {
      if (!sourceNode || !audioCtx) return {pending: true, clipId: range.clipId, partId: range.partId};
      const elapsed = Math.max(0, audioCtx.currentTime - ctxStart);
      const cur = range.start + elapsed;
      if (cur >= range.end + 0.03) {
        finishClip(range.clipId, range.partId);
        return {ended: true};
      }
      return {
        time: cur,
        elapsed,
        clipDur: range.clipDur || Math.max(0.05, range.end - range.start),
        clipId: range.clipId,
        partId: range.partId,
        isFullTrack: range.clipId === null && range.partId === null,
      };
    }
    if (seekPending || audio.seeking) return {pending: true, clipId: range.clipId, partId: range.partId};
    const cur = audio.currentTime;
    if (audio.ended || (!audio.paused && cur >= range.end)) {
      finishClip(range.clipId, range.partId);
      return {ended: true};
    }
    return {
      time: cur,
      elapsed: Math.max(0, cur - range.start),
      clipDur: range.clipDur || Math.max(0.05, range.end - range.start),
      clipId: range.clipId,
      partId: range.partId,
      isFullTrack: range.clipId === null && range.partId === null,
    };
  }

  function load(nextUrl) {
    stop();
    clipCache.clear();
    url = nextUrl || null;
    audio.removeAttribute('src');
    audio.load();
    if (url) audio.src = url;
    preloadBuffer(url);
  }

  audio.addEventListener('ended', () => { if (playing) stop(); });
  audio.addEventListener('error', () => { if (playing) stop(); });

  return {
    load,
    playRange,
    playClipUrl,
    stop,
    poll,
    hasAudio: () => Boolean(url),
    isPlaying: () => playing,
    activeClipId: () => (playing ? (range?.clipId ?? null) : null),
    activePartId: () => (playing ? (range?.partId ?? null) : null),
  };
}

#!/usr/bin/env node
import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { createReadStream, existsSync } from 'node:fs';
import { link, mkdtemp, readFile, rm, writeFile } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { availableParallelism } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { parseArgs } from 'node:util';
import { VIDEO_QUALITY_PRESETS, createCanvasWorker, probeCanvasEncoder } from './export-canvas.mjs';

function resolveFfmpegBin() {
  if (process.env.FFMPEG_BIN && existsSync(process.env.FFMPEG_BIN)) return process.env.FFMPEG_BIN;
  for (const candidate of ['/opt/homebrew/bin/ffmpeg', '/usr/local/bin/ffmpeg', '/opt/local/bin/ffmpeg']) {
    if (existsSync(candidate)) return candidate;
  }
  return 'ffmpeg';
}

const defaultArgs = {
  width: { type: 'string', default: '1080' },
  height: { type: 'string' },
  fps: { type: 'string', default: '30' },
  from: { type: 'string', default: '0' },
  to: { type: 'string' },
  workers: { type: 'string' },
  browser: { type: 'string' },
  'video-json': { type: 'string' },
  'video-quality': { type: 'string', default: 'ultra' },
  'video-bitrate': { type: 'string' },
  'audio-bitrate': { type: 'string', default: '320k' },
  'audio-master': { type: 'string' },
  'software-renderer': { type: 'boolean' },
  progress: { type: 'boolean' },
  'cancel-on-stdin-close': { type: 'boolean' },
};

const softwareGL = ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'];

async function openCapture(chromium, executablePath, viewport, url, signal, args = [], useMaster = false) {
  signal.throwIfAborted();
  const browser = await chromium.launch({ executablePath, args });
  let closing;
  const close = () => {
    signal.removeEventListener('abort', abort);
    return closing ??= browser.close();
  };
  const abort = () => { close().catch(() => {}); };
  signal.addEventListener('abort', abort, { once: true });
  try {
    signal.throwIfAborted();
    const page = await browser.newPage({ viewport, deviceScaleFactor: 1 });
    await page.goto(url.href);
    await page.waitForFunction(() => window.dataStory?.duration || document.querySelector('#message')?.hidden === false,
      undefined, { timeout: 15_000 });
    const info = await page.evaluate(async skipSoundtrack => {
      if (document.fonts?.ready) await document.fonts.ready;
      const ds = window.dataStory;
      return {
        duration: ds?.duration,
        message: document.querySelector('#message')?.textContent,
        canvasCapture: Boolean(ds?.canvas),
        stateless: Boolean(ds?.stateless),
        soundtrack: skipSoundtrack ? null : (ds?.soundtrack ?? null),
      };
    }, useMaster);
    if (info.duration > 0) return { browser, close, page, ...info, softwareRenderer: args === softwareGL };
    await close();
    return { failure: info.message?.trim() || 'The player did not initialize with WebGL 2' };
  } catch (error) {
    await close();
    signal.throwIfAborted();
    if (error.name === 'TimeoutError') return { failure: 'The player did not initialize within 15 seconds' };
    throw error;
  }
}

async function openWorkerPage(browser, viewport, url, signal) {
  signal.throwIfAborted();
  const context = await browser.newContext({ viewport, deviceScaleFactor: 1 });
  try {
    const page = await context.newPage();
    await page.goto(url.href);
    await page.waitForFunction(() => window.dataStory?.duration > 0 && (!document.fonts || document.fonts.status === 'loaded'),
      undefined, { timeout: 15_000 });
    return { context, page };
  } catch (error) {
    await context.close().catch(() => {});
    throw error;
  }
}

function chooseWorkers(frames, width, height, stateless, override) {
  if (!stateless) return 1;
  if (override !== undefined) {
    const n = Number(override);
    if (!Number.isInteger(n) || n < 1 || n > 16) throw new Error('--workers must be an integer from 1 to 16');
    return Math.min(n, Math.max(1, Math.floor(frames / 24)));
  }
  if (frames < 90) return 1;
  const cpus = Math.max(1, availableParallelism());
  // Sweet spot across both 1080p and 4K: each worker runs Canvas2D + multi-threaded H.264 encode,
  // so ~half of logical cores (capped at 6) saturates performance cores without cache/thread thrash.
  const cap = Math.min(6, Math.max(2, Math.floor(cpus * 0.5)));
  return Math.min(cap, Math.max(1, Math.floor(frames / 45)));
}

function h264MuxArgs(fps) {
  const timestamps = `setts=pts=N/(${fps}*TB):dts=N/(${fps}*TB):duration=1/(${fps}*TB)`;
  // Both VideoToolbox and OpenH264 emit limited-range BT.709 YUV420P (16..235)
  // even when Chromium's WebCodecs metadata echoes the input canvas fullRange flag.
  // Also populate SPS VUI timing_info (tick_rate = 2 * fps) so players & transcoders
  // never fall back to a guessed framerate on raw Annex-B streams.
  return [
    '-c:v', 'copy',
    '-bsf:v', `${timestamps},h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0:tick_rate=${fps * 2}`,
    '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-color_range', 'tv',
    '-video_track_timescale', String(fps * 1000),
  ];
}

async function exportVideo() {
  const { values, positionals } = parseArgs({ options: defaultArgs, allowPositionals: true });
  if (positionals.length !== 2 || !positionals[1].endsWith('.mp4')) {
    throw new Error('Usage: node scripts/export.mjs story.html story.mp4 [--width 1080] [--height 1920] [--fps 30] [--from 0] [--to 12] [--workers N] [--browser path] [--software-renderer]');
  }
  const [input, output] = positionals.map((path) => resolve(path));
  const width = Number(values.width);
  const height = values.height === undefined ? Math.round(width * 8 / 9) * 2 : Number(values.height);
  const fps = Number(values.fps);
  const from = Number(values.from);
  const videoQuality = values['video-quality'] || 'ultra';
  const audioBitrate = values['audio-bitrate'] || '320k';
  const rawVBitrate = values['video-bitrate'];
  let videoBitrate = 0;
  if (rawVBitrate !== undefined && rawVBitrate !== '') {
    const parsed = /^(\d+(?:\.\d+)?)([mk]?)$/i.exec(rawVBitrate.trim());
    if (!parsed) throw new Error('--video-bitrate must be bps or suffixed with M/k (e.g. 80M)');
    const scale = parsed[2].toLowerCase() === 'm' ? 1_000_000 : parsed[2].toLowerCase() === 'k' ? 1_000 : 1;
    videoBitrate = Math.round(Number(parsed[1]) * scale);
  }
  if (!Object.hasOwn(VIDEO_QUALITY_PRESETS, videoQuality)) {
    throw new Error('--video-quality must be one of: standard, high, ultra, master');
  }
  if (!['192k', '256k', '320k', 'alac'].includes(audioBitrate)) {
    throw new Error('--audio-bitrate must be one of: 192k, 256k, 320k, alac');
  }
  const audioMasterPath = values['audio-master'] && existsSync(resolve(values['audio-master']))
    ? resolve(values['audio-master'])
    : null;
  if (![width, height].every(size => Number.isInteger(size) && size >= 180 && size <= 3840 && size % 2 === 0)) {
    throw new Error('Width and height must be even integers from 180 to 3840');
  }
  if (!Number.isInteger(fps) || fps < 1 || fps > 60) throw new Error('--fps must be an integer from 1 to 60');
  const { chromium } = createRequire(import.meta.url)('playwright');
  const viewport = { width, height };
  const url = pathToFileURL(input);
  url.searchParams.set('capture', '1');
  const controller = new AbortController();
  const { signal } = controller;
  const watchStdin = values['cancel-on-stdin-close'];
  if (watchStdin) {
    process.stdin.once('end', () => controller.abort());
    process.stdin.resume();
  }
  let capture;
  let encoder;
  let scratch;
  const stopEncoder = () => {
    if (encoder?.exitCode === null && encoder.signalCode === null) {
      encoder.stdin?.destroy();
      encoder.kill();
    }
  };
  signal.addEventListener('abort', stopEncoder, { once: true });
  try {
    const master = values['video-json'];
    // Overlap reading video.json and creating scratch dir with browser launch!
    const masterSoundtrackPromise = master
      ? readFile(master, 'utf8').then(text => JSON.parse(text).soundtrack ?? null)
      : Promise.resolve(null);
    const scratchPromise = mkdtemp(join(dirname(output), '.story-export-'));

    const browser = values.browser || process.env.RHYTHM_CHROME;
    const modes = values['software-renderer'] ? [softwareGL] : [[], softwareGL];
    let failure;
    for (const args of modes) {
      const attempt = await openCapture(chromium, browser, viewport, url, signal, args, Boolean(master));
      if (attempt.duration) {
        capture = attempt;
        break;
      }
      failure = attempt.failure;
    }
    if (!capture) throw new Error(failure);
    const { page, duration, canvasCapture, stateless, soundtrack: embedded } = capture;
    const to = values.to === undefined ? duration : Number(values.to);
    if (!Number.isFinite(from) || !Number.isFinite(to) || from < 0 || from >= to || to > duration) {
      throw new Error('Export must satisfy 0 <= from < to <= ' + duration);
    }

    const preferHardware = !capture.softwareRenderer && process.platform === 'darwin' && process.arch === 'arm64';
    const [resolvedScratch, masterSoundtrack, encoderSpec] = await Promise.all([
      scratchPromise,
      masterSoundtrackPromise,
      canvasCapture ? probeCanvasEncoder(page, {
        width, height, fps, preferHardware, videoQuality, videoBitrate,
      }) : Promise.resolve(null),
    ]);
    scratch = resolvedScratch;
    const tempVideo = join(scratch, 'story.mp4');
    const frames = Math.max(1, Math.ceil((to - from) * fps - 1e-9));
    const soundtrack = master ? masterSoundtrack : embedded;
    const score = audioMasterPath || join(scratch, soundtrack ? 'soundtrack' : 'score.wav');
    const writeAudioPromise = audioMasterPath
      ? Promise.resolve()
      : soundtrack
        ? writeFile(score, Buffer.from(soundtrack.data, 'base64'))
        : Promise.resolve();
    const length = frames / fps;
    const isFullSpan = from === 0 && Math.abs(to - duration) < 0.05;
    const trim = `apad,atrim=start=${from}:end=${to},asetpts=PTS-STARTPTS`;
    const audioFilters = `${trim},apad`;
    const hasAudio = Boolean(audioMasterPath || soundtrack);
    const aacCodec = process.platform === 'darwin' ? 'aac_at' : 'aac';
    let audio;
    if (!hasAudio) {
      audio = ['-map', '0:v:0', '-an'];
    } else if (audioMasterPath) {
      if (audioBitrate === 'alac' && isFullSpan) {
        audio = ['-i', score, '-map', '0:v:0', '-map', '1:a:0', '-c:a', 'copy', '-t', String(length)];
      } else if (audioBitrate === 'alac') {
        audio = ['-i', score, '-map', '0:v:0', '-map', '1:a:0', '-c:a', 'alac', '-af', audioFilters, '-t', String(length)];
      } else {
        audio = ['-i', score, '-map', '0:v:0', '-map', '1:a:0', '-c:a', aacCodec, '-b:a', audioBitrate,
          ...(isFullSpan ? [] : ['-af', audioFilters]), '-t', String(length)];
      }
    } else {
      const sourceBitrate = soundtrack?.bitrate || '192k';
      const canCopyAudio = Boolean(
        soundtrack?.premastered && soundtrack.mime === 'audio/mp4' && isFullSpan && audioBitrate === sourceBitrate,
      );
      if (canCopyAudio) {
        audio = ['-i', score, '-map', '0:v:0', '-map', '1:a:0', '-c:a', 'copy', '-t', String(length)];
      } else if (audioBitrate === 'alac') {
        audio = ['-i', score, '-map', '0:v:0', '-map', '1:a:0', '-c:a', 'alac', '-af', audioFilters, '-t', String(length)];
      } else {
        audio = ['-i', score, '-map', '0:v:0', '-map', '1:a:0', '-c:a', aacCodec, '-b:a', audioBitrate, '-af', audioFilters, '-t', String(length)];
      }
    }

    // Sample halfway to the next presentation timestamp so a hit lands on
    // its nearest frame. The last frame also covers the end of the trim.
    const sampleTime = frame => frame === frames - 1 ? Math.max(from, to - 1e-6) : from + (frame + .5) / fps;
    let nextProgress = fps;
    const reportProgress = written => {
      if (values.progress && (written >= nextProgress || written === frames)) {
        console.log(`frames ${written}/${frames}`);
        nextProgress = (Math.floor(written / fps) + 1) * fps;
      }
    };

    async function encode(inputArgs, videoArgs, writeFrames) {
      signal.throwIfAborted();
      await writeAudioPromise;
      // Pin movie timescale to 1000 so FFmpeg 8/9 does not compute LCM(video_ts, 44100)
      // (= 176,400,000), which overflows 32-bit mvhd/elst at 24.3s and corrupts audio
      // edit-list duration & A/V sync in Apple CoreAudio / QuickTime / Safari.
      encoder = spawn(resolveFfmpegBin(), ['-hide_banner', '-loglevel', 'error', '-n', ...inputArgs, ...audio,
        ...videoArgs, '-movie_timescale', '1000', '-movflags', '+faststart', tempVideo],
      { stdio: [writeFrames ? 'pipe' : 'ignore', 'inherit', 'inherit'] });
      let streamError;
      encoder.stdin?.on('error', error => { streamError = error; });
      const completed = once(encoder, 'close').then(([code]) => {
        if (code !== 0) throw new Error('FFmpeg stopped with code ' + code);
      });
      completed.catch(() => {});
      try {
        if (writeFrames) {
          await writeFrames(async image => {
            signal.throwIfAborted();
            if (streamError) throw streamError;
            if (!encoder.stdin.write(image)) await Promise.race([once(encoder.stdin, 'drain'), completed]);
          });
          encoder.stdin.end();
        }
        await completed;
      } finally {
        stopEncoder();
        await completed.catch(() => {});
        encoder = undefined;
      }
    }

    let accelerated = false;
    let usedWorkers = 1;
    let usedHardware = false;

    if (encoderSpec?.supported) {
      const workers = chooseWorkers(frames, width, height, stateless, values.workers);
      // 2-second GOP-aligned work-stealing chunks match encoder gopInterval (2*fps) so workers
      // avoid wasting bitrate on frequent forced IDR keyframes while balancing climax vs intro cost.
      const chunkFrames = workers === 1
        ? frames
        : Math.max(48, Math.min(120, Math.round(fps * 2)));
      const chunks = [];
      for (let start = 0; start < frames; start += chunkFrames) {
        const end = Math.min(start + chunkFrames, frames);
        const idx = chunks.length;
        chunks.push({ idx, start, count: end - start, path: join(scratch, `chunk-${idx}.h264`) });
      }
      const spillToDisk = chunks.length > 80;
      const chunkWaiters = chunks.map(() => {
        let resolve, reject;
        const promise = new Promise((res, rej) => { resolve = res; reject = rej; });
        promise.catch(() => {});
        return { promise, resolve, reject };
      });
      const extraContexts = [];
      const activeWorkers = [];
      const pendingWrites = [];
      let nextChunk = 0;
      let doneFrames = 0;
      let abortedErr = null;

      const failAll = err => {
        if (!abortedErr) abortedErr = err;
        for (const w of chunkWaiters) w?.reject(err);
      };

      try {
        // Stream completed Annex-B chunks into FFmpeg in order as soon as each chunk finishes
        // (zero disk I/O for normal videos <= 80 chunks; spills to temp files only for very long films).
        const muxPromise = (async () => {
          await chunkWaiters[0].promise;
          const videoArgs = h264MuxArgs(fps);
          await encode(['-f', 'h264', '-framerate', String(fps), '-i', '-'], videoArgs, async write => {
            for (let i = 0; i < chunks.length; i++) {
              const payload = await chunkWaiters[i].promise;
              chunkWaiters[i] = null; // allow GC immediately after muxing
              if (Buffer.isBuffer(payload)) {
                await write(payload);
              } else {
                for await (const buf of createReadStream(payload, { highWaterMark: 1024 * 1024 })) {
                  await write(buf);
                }
                rm(payload, { force: true }).catch(() => {});
              }
            }
          });
        })();
        muxPromise.catch(() => {});

        const runWorker = async idx => {
          let workerPage = page;
          let workerCtx = null;
          let session = null;
          try {
            if (idx > 0) {
              const opened = await openWorkerPage(capture.browser, viewport, url, signal);
              workerPage = opened.page;
              workerCtx = opened.context;
              extraContexts.push(workerCtx);
            }
            session = await createCanvasWorker(workerPage, { width, height, fps, encoderSpec });
            if (!session) throw new Error('Canvas encoder session failed to initialize');
            activeWorkers.push(session);
            if (idx === 0) usedHardware = session.hardware;

            while (!abortedErr) {
              signal.throwIfAborted();
              const k = nextChunk++;
              if (k >= chunks.length) break;
              const chunk = chunks[k];
              const times = Array.from({ length: chunk.count }, (_, j) => sampleTime(chunk.start + j));
              const h264Buf = await session.encodeChunk(times, signal);
              if (spillToDisk) {
                const writeP = writeFile(chunk.path, h264Buf).then(
                  () => {
                    doneFrames += chunk.count;
                    reportProgress(doneFrames);
                    chunkWaiters[k]?.resolve(chunk.path);
                  },
                  err => { failAll(err); throw err; },
                );
                pendingWrites.push(writeP);
              } else {
                doneFrames += chunk.count;
                reportProgress(doneFrames);
                chunkWaiters[k]?.resolve(h264Buf);
              }
            }
          } catch (err) {
            failAll(err);
            throw err;
          } finally {
            if (session) await session.close();
            if (workerCtx) await workerCtx.close().catch(() => {});
          }
        };

        await Promise.all([
          ...Array.from({ length: Math.min(workers, chunks.length) }, (_, idx) => runWorker(idx)),
          muxPromise,
        ]);
        await Promise.all(pendingWrites);
        accelerated = true;
        usedWorkers = Math.min(workers, chunks.length);
      } catch (error) {
        signal.throwIfAborted();
        console.warn(`Canvas encoding failed, retrying with FFmpeg: ${error.message}`);
        stopEncoder();
        await rm(tempVideo, { force: true });
        nextProgress = fps;
        if (values.progress) console.log(`frames 0/${frames}`);
      } finally {
        await Promise.all(activeWorkers.map(w => w.close().catch(() => {})));
        await Promise.all(extraContexts.map(ctx => ctx.close().catch(() => {})));
        await Promise.all(chunks.map(c => rm(c.path, { force: true })));
      }
    }

    if (!accelerated) {
      // Canvas JPEG uses full-range JFIF YCbCr. Browser screenshots are sRGB PNG.
      const color = 'colorspace=all=bt709:iprimaries=bt709:itrc=iec61966-2-1:irange=pc:range=tv:format=yuv420p';
      const videoFilter = canvasCapture ? `${color}:ispace=bt470bg`
        : `scale=out_color_matrix=bt709:out_range=full,format=yuv444p,${color}:ispace=bt709`;
      const jpegBatch = 8;
      const qSpec = VIDEO_QUALITY_PRESETS[videoQuality] || VIDEO_QUALITY_PRESETS.ultra;
      await encode(['-f', 'image2pipe', '-framerate', String(fps), '-vcodec', canvasCapture ? 'mjpeg' : 'png', '-i', '-'],
        ['-c:v', 'libx264', '-preset', qSpec.preset, '-threads', '0', '-vf', videoFilter, '-pix_fmt', 'yuv420p',
          '-crf', qSpec.crf, '-g', String(Math.max(1, 2 * fps)),
          '-color_primaries', 'bt709', '-color_trc', 'bt709', '-colorspace', 'bt709', '-color_range', 'tv',
          '-video_track_timescale', String(fps * 1000)], async write => {
          if (canvasCapture) {
            for (let start = 0; start < frames; start += jpegBatch) {
              signal.throwIfAborted();
              const end = Math.min(start + jpegBatch, frames);
              const times = Array.from({ length: end - start }, (_, i) => sampleTime(start + i));
              const batchEncoded = await page.evaluate(ts => ts.map(time => {
                window.dataStory.setTime(time);
                return window.dataStory.canvas?.toDataURL('image/jpeg', .96).split(',', 2)[1] || '';
              }), times);
              for (let i = 0; i < batchEncoded.length; i++) {
                await write(Buffer.from(batchEncoded[i], 'base64'));
                reportProgress(start + i + 1);
              }
            }
          } else {
            for (let frame = 0; frame < frames; frame++) {
              signal.throwIfAborted();
              await page.evaluate(time => window.dataStory.setTime(time), sampleTime(frame));
              const image = await page.screenshot({ type: 'png', timeout: 30_000 });
              await write(image);
              reportProgress(frame + 1);
            }
          }
        });
    }
    signal.throwIfAborted();
    await link(tempVideo, output);
    const mbpsTag = accelerated && encoderSpec?.bitrate ? ` · ${(encoderSpec.bitrate / 1e6).toFixed(1)}Mbps` : ` · CRF ${VIDEO_QUALITY_PRESETS[videoQuality].crf}`;
    const modeTag = accelerated
      ? ` (Canvas H.264${usedHardware ? ' HW' : ''}${usedWorkers > 1 ? ` ×${usedWorkers}` : ''}${mbpsTag} / ${audioBitrate})`
      : ` (FFmpeg x264${mbpsTag} / ${audioBitrate})`;
    console.log(`${frames} frames, ${viewport.width}×${viewport.height} at ${fps} FPS${modeTag} → ${output}`);
  } finally {
    if (watchStdin) process.stdin.destroy();
    stopEncoder();
    await capture?.close();
    if (scratch) await rm(scratch, { recursive: true, force: true });
  }
}

try {
  await exportVideo();
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
}

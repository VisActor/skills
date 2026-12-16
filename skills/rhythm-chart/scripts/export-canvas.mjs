// Keep hardware VideoToolbox MP4s in Rec.709 by doing the transfer conversion on the GPU.
// The texture already uses Rec.709/sRGB primaries.
const vertexShader = `#version 300 es
out vec2 uv;
void main() {
  uv = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
  gl_Position = vec4(uv * 2.0 - 1.0, 0.0, 1.0);
}`;

const fragmentShader = `#version 300 es
precision highp float;
uniform sampler2D source;
in vec2 uv;
out vec4 color;
void main() {
  vec3 srgb = texture(source, uv).rgb;
  vec3 linear = mix(pow((srgb + 0.055) / 1.055, vec3(2.4)), srgb / 12.92,
                    lessThanEqual(srgb, vec3(0.04045)));
  vec3 rec709 = mix(1.099 * pow(linear, vec3(0.45)) - 0.099, 4.5 * linear,
                    lessThan(linear, vec3(0.018)));
  color = vec4(rec709, 1.0);
}`;

const AVC_CODECS = ['avc1.64003c', 'avc1.640034', 'avc1.640033', 'avc1.4d0034', 'avc1.420034'];

export const VIDEO_QUALITY_PRESETS = {
  standard: { mult: 1.0, cap: 60_000_000, crf: '18', preset: 'medium' },
  high: { mult: 1.55, cap: 95_000_000, crf: '15', preset: 'medium' },
  ultra: { mult: 2.3, cap: 140_000_000, crf: '13', preset: 'medium' },
  master: { mult: 3.2, cap: 185_000_000, crf: '11', preset: 'slow' },
};

export function targetVideoBitrate(width, height, fps, videoQuality = 'ultra', explicitBitrate = 0) {
  if (Number.isFinite(explicitBitrate) && explicitBitrate >= 1_000_000) {
    return Math.min(240_000_000, Math.round(explicitBitrate));
  }
  const spec = VIDEO_QUALITY_PRESETS[videoQuality] || VIDEO_QUALITY_PRESETS.ultra;
  const raw = Math.round(width * height * 5.05 * spec.mult * Math.pow(fps / 30, 0.72));
  return Math.min(spec.cap, Math.max(3_500_000, raw));
}

export async function probeCanvasEncoder(page, {
  width, height, fps, preferHardware = false, videoQuality = 'ultra', videoBitrate = 0,
}) {
  const desiredBitrate = targetVideoBitrate(width, height, fps, videoQuality, videoBitrate);
  const bitrateCandidates = [desiredBitrate, 120_000_000, 80_000_000, 60_000_000]
    .filter((b, idx, arr) => b <= desiredBitrate && arr.indexOf(b) === idx);
  return page.evaluate(async ({ width, height, fps, preferHardware, codecs, bitrateCandidates }) => {
    const source = window.dataStory?.canvas;
    if (!source || !window.VideoEncoder || !window.VideoFrame ||
        source.width !== width || source.height !== height) {
      return { supported: false };
    }
    const attempts = preferHardware
      ? [
          { hardwareAcceleration: 'prefer-hardware', useRec709Shader: true },
          { hardwareAcceleration: 'no-preference', useRec709Shader: false },
        ]
      : [{ hardwareAcceleration: 'no-preference', useRec709Shader: false }];

    for (const attempt of attempts) {
      if (attempt.useRec709Shader && !window.OffscreenCanvas) continue;
      for (const bitrate of bitrateCandidates) {
        for (const codec of codecs) {
          const config = {
            codec, width, height, framerate: fps, bitrate,
            bitrateMode: 'variable',
            hardwareAcceleration: attempt.hardwareAcceleration,
            latencyMode: 'quality', avc: { format: 'annexb' },
          };
          try {
            const res = await VideoEncoder.isConfigSupported(config);
            if (res?.supported) {
              return {
                supported: true,
                codec,
                bitrate,
                hardwareAcceleration: attempt.hardwareAcceleration,
                useRec709Shader: attempt.useRec709Shader,
              };
            }
          } catch {}
        }
      }
    }
    return { supported: false };
  }, { width, height, fps, preferHardware, codecs: AVC_CODECS, bitrateCandidates });
}

// Create a persistent WebCodecs H.264 encoder session on a worker page.
// Each encodeChunk() encodes one GOP-aligned Annex-B slice starting on an IDR keyframe,
// flushes cleanly, and returns a single merged base64 buffer for minimal CDP overhead.
export async function createCanvasWorker(page, { width, height, fps, encoderSpec }) {
  const spec = encoderSpec || await probeCanvasEncoder(page, { width, height, fps, preferHardware: true });
  if (!spec?.supported) return null;

  const ready = await page.evaluate(async ({ width, height, fps, spec, vertexShader, fragmentShader }) => {
    const source = window.dataStory.canvas;
    if (!window.VideoEncoder || !window.VideoFrame || source.width !== width || source.height !== height) return false;
    const config = {
      codec: spec.codec, width, height, framerate: fps,
      bitrate: spec.bitrate,
      bitrateMode: 'variable',
      hardwareAcceleration: spec.hardwareAcceleration,
      latencyMode: 'quality', avc: { format: 'annexb' },
    };

    const useShader = Boolean(spec.useRec709Shader);
    let surface = source;
    let gl = null;
    if (useShader) {
      surface = new OffscreenCanvas(width, height);
      gl = surface.getContext('webgl2', { alpha: false, antialias: false, preserveDrawingBuffer: true });
      if (!gl) return false;
      const program = gl.createProgram();
      for (const [type, code] of [[gl.VERTEX_SHADER, vertexShader], [gl.FRAGMENT_SHADER, fragmentShader]]) {
        const shader = gl.createShader(type);
        gl.shaderSource(shader, code);
        gl.compileShader(shader);
        gl.attachShader(program, shader);
        gl.deleteShader(shader);
      }
      gl.linkProgram(program);
      if (!gl.getProgramParameter(program, gl.LINK_STATUS)) throw Error('Could not prepare Rec.709 conversion');
      gl.useProgram(program);
      gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
      gl.pixelStorei(gl.UNPACK_COLORSPACE_CONVERSION_WEBGL, gl.NONE);
      gl.texStorage2D(gl.TEXTURE_2D, 1, gl.RGBA8, width, height);
    }

    const toB64 = Uint8Array.prototype.toBase64
      ? data => data.toBase64()
      : data => {
          const parts = [];
          const step = 0x8000;
          for (let i = 0; i < data.length; i += step) {
            parts.push(String.fromCharCode.apply(null, data.subarray(i, i + step)));
          }
          return btoa(parts.join(''));
        };

    let error = null;
    let produced = 0;
    let sent = 0;
    let seqIndex = 0;
    let expectedHead = 0;
    const expectedTs = [];
    let rawChunks = [];
    let totalBytes = 0;
    let dequeueWake = null;

    const wake = () => {
      if (dequeueWake) { const fn = dequeueWake; dequeueWake = null; fn(); }
    };

    const encoder = new VideoEncoder({
      output(chunk, metadata) {
        const space = metadata?.decoderConfig?.colorSpace;
        if (useShader && space && (space.primaries !== 'bt709' || space.matrix !== 'bt709' || space.fullRange !== false)) {
          error = Error('Canvas encoder did not produce limited-range Rec.709 YUV');
          wake();
          return;
        }
        const wantTs = expectedTs[expectedHead++];
        if (chunk.timestamp !== wantTs) {
          error = Error('Canvas encoder changed frame order');
          wake();
          return;
        }
        const data = new Uint8Array(chunk.byteLength);
        chunk.copyTo(data);
        rawChunks.push(data);
        totalBytes += data.byteLength;
        produced++;
        wake();
      },
      error(failure) { error = failure; wake(); },
    });
    encoder.ondequeue = wake;
    encoder.configure(config);

    const gopInterval = Math.max(1, 2 * fps);
    const frameDuration = Math.round(1e6 / fps);

    window.rhythmCanvasEncoder = {
      async encodeChunk(times) {
        const startProduced = produced;
        const count = times.length;
        for (let i = 0; i < count; i++) {
          const deadline = performance.now() + 20_000;
          while (!error && (encoder.encodeQueueSize >= 8 || sent - produced >= 48)) {
            if (performance.now() >= deadline) throw Error('Canvas encoder stopped advancing');
            await new Promise(resolve => {
              dequeueWake = resolve;
              setTimeout(resolve, 6);
            });
          }
          if (error) throw error;
          if (gl && gl.isContextLost()) throw Error('Canvas encoder lost its graphics context');
          window.dataStory.setTime(times[i]);
          if (gl) {
            gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, 0, gl.RGBA, gl.UNSIGNED_BYTE, source);
            gl.drawArrays(gl.TRIANGLES, 0, 3);
            gl.flush();
          }
          const timestamp = Math.round((seqIndex++) * 1e6 / fps);
          expectedTs.push(timestamp);
          sent++;
          const frame = new VideoFrame(surface, { timestamp, duration: frameDuration });
          try {
            encoder.encode(frame, { keyFrame: i % gopInterval === 0 });
          } finally {
            frame.close();
          }
        }
        let timeout;
        try {
          await Promise.race([encoder.flush(), new Promise((_, reject) => {
            timeout = setTimeout(() => reject(Error('Canvas encoder did not finish')), 20_000);
          })]);
        } finally {
          clearTimeout(timeout);
        }
        if (error) throw error;
        const got = produced - startProduced;
        if (got !== count) throw Error(`Canvas encoder wrote ${got} of ${count} frames`);
        // Compact expectedTs queue and merge NAL chunks into a single contiguous transfer buffer.
        expectedTs.length = 0;
        expectedHead = 0;
        const merged = new Uint8Array(totalBytes);
        let offset = 0;
        for (let k = 0; k < rawChunks.length; k++) {
          merged.set(rawChunks[k], offset);
          offset += rawChunks[k].byteLength;
        }
        rawChunks = [];
        totalBytes = 0;
        return { base64: toB64(merged), count: got };
      },
      close() {
        if (encoder.state !== 'closed') encoder.close();
        gl?.getExtension('WEBGL_lose_context')?.loseContext();
        delete window.rhythmCanvasEncoder;
      },
    };
    return true;
  }, { width, height, fps, spec, vertexShader, fragmentShader });

  if (!ready) return null;
  return {
    hardware: Boolean(spec.useRec709Shader),
    codec: spec.codec,
    async encodeChunk(times, signal) {
      signal?.throwIfAborted();
      const res = await page.evaluate(ts => window.rhythmCanvasEncoder.encodeChunk(ts), times);
      signal?.throwIfAborted();
      return Buffer.from(res.base64, 'base64');
    },
    async close() {
      await page.evaluate(() => window.rhythmCanvasEncoder?.close()).catch(() => {});
    },
  };
}

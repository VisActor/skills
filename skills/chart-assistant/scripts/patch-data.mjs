#!/usr/bin/env node
import { gunzipSync, inflateSync, gzipSync } from 'node:zlib';
import { randomUUID } from 'node:crypto';
import { readFileSync, realpathSync, openSync, closeSync, writeFileSync, linkSync, renameSync, unlinkSync, lstatSync } from 'node:fs';
import { resolve, dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const compressed = 'COMPRESSED_BASE64:';
const maxDecodedBytes = 64 * 1024 * 1024;
const credentialKey = /token|cookie|secret|authorization|privatekey|apikey|password|passwd|bearer/i;
const credentialText = /bearer\s+\S|\bBasic\s+[A-Za-z0-9._~+\/=-]{8,}|AKLT[\w+/-]+|session[_ -]?cookie|-----BEGIN [\w ]*PRIVATE KEY-----|(?:token|cookie|secret|authorization|private[_ -]?key|api[_ -]?key|password|passwd|bearer)["']?\s*[:=]/i;
const signedQuery = /[?&](?:x-(?:[a-z0-9-]+-)?signature|signature|sig|access_token|token)=[^&\s]+/i;
function hasShortBasicAuth(text) {
  for (const [, token] of text.matchAll(/\bBasic\s+([A-Za-z0-9+/]{4,}={0,2})(?=[\s"'`,;)\]}]|$)/g)) {
    const buf = Buffer.from(token, 'base64');
    if (buf.length >= 3 && buf.toString('base64').replace(/=+$/, '') === token.replace(/=+$/, '')) {
      const decoded = buf.toString('utf8');
      if (decoded.includes(':') && /^[\x20-\x7e]+$/.test(decoded)) return true;
    }
  }
  return false;
}
const supportedTemplates = new Set([
  'bar', 'barGroup', 'barPercent', 'horizontalBar', 'horizontalBarGroup', 'horizontalBarPercent',
  'line', 'area', 'areaPercent', 'pie', 'rose', 'dualAxis', 'waterfall', 'waterfallDecrease',
  'scatter', 'radar', 'funnel', 'mekko', 'mekkoPercent', 'butterfly', 'dumbbell'
]);
const object = v => v !== null && typeof v === 'object' && !Array.isArray(v);
const nonempty = v => typeof v === 'string' && v.trim().length > 0;
const scalar = v => typeof v === 'string' || typeof v === 'boolean' || Number.isFinite(v);
const own = (v, k) => v != null && Object.hasOwn(v, k);
const at = (root, path) => path.reduce((node, key) => node[key], root);
const same = (a, b) => Array.isArray(a) && a.length === b.length && a.every((x, i) => x === b[i]);

function fail(status, message) {
  throw Object.assign(new Error(message), { status });
}
function valid(ok, message = '输入格式不正确') {
  if (!ok) fail('INVALID_INPUT', message);
}
function shape(ok, message = '数据结构无法安全同步') {
  if (!ok) fail('UNSUPPORTED_DATA_SHAPE', message);
}
function conflict(ok, message) {
  if (!ok) fail('CONFLICT', message);
}

function checkNumber(value) {
  valid(Number.isFinite(value) && Math.abs(value) <= Number.MAX_SAFE_INTEGER, '数值超过安全范围');
}

function checkJsonNumbers(text) {
  // Node 18 的 JSON.parse 会先舍入超长整数。按原文检查数值字面量，跳过引号内的业务 ID。
  let quoted = false;
  for (const [token] of text.matchAll(/\\.|"|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?/g)) {
    if (token === '"') quoted = !quoted;
    else if (!quoted) checkNumber(Number(token));
  }
}

export function parseJson(text) {
  checkJsonNumbers(text);
  try {
    return JSON.parse(text);
  } catch {
    fail('INVALID_INPUT', 'JSON 解析失败');
  }
}

function unpack(text, maxOutputLength = maxDecodedBytes) {
  const encoded = text.slice(compressed.length);
  const bytes = Buffer.from(encoded, 'base64');
  valid(bytes.length && bytes.toString('base64') === encoded, '压缩编码无效');
  try {
    const decompress = bytes[0] === 0x1f && bytes[1] === 0x8b ? gunzipSync : inflateSync;
    return new TextDecoder('utf-8', { fatal: true }).decode(decompress(bytes, { maxOutputLength }));
  } catch {
    fail('INVALID_INPUT', '保存态解压失败');
  }
}

// 安全扫描不改变协议表示。未知扩展中的 JSON、压缩字符串和对象键也可能携带凭证。
export function assertSafe(input) {
  let remaining = maxDecodedBytes;
  function scan(value, depth, encodedDepth) {
    valid(depth <= 128 && encodedDepth <= 8, '嵌套层数超过安全检查上限');
    if (typeof value === 'number') return checkNumber(value);
    if (typeof value === 'string') {
      const text = value.trim();
      const zipped = text.startsWith(compressed);
      const encoded = zipped || ['{', '[', '"'].includes(text[0]);
      if (encoded) valid(remaining > 0 && encodedDepth < 8, '编码内容超过安全检查上限');
      const raw = zipped ? unpack(text, remaining) : text;
      valid(!credentialText.test(raw) && !signedQuery.test(raw) && !hasShortBasicAuth(raw), '包含敏感认证内容');
      if (!encoded) return;
      remaining -= Buffer.byteLength(raw);
      valid(remaining >= 0, '编码内容超过安全检查上限');
      if (zipped && raw.trim().startsWith(compressed)) return scan(raw, depth + 1, encodedDepth + 1);
      let nested;
      try {
        nested = JSON.parse(raw);
      } catch {
        // "[季度] 销量"等普通文案只需通过上面的明文检查。
        return;
      }
      checkJsonNumbers(raw);
      return scan(nested, depth + 1, encodedDepth + 1);
    }
    if (value === null || typeof value === 'boolean') return;
    if (Array.isArray(value)) {
      valid(Object.keys(value).length === value.length);
      for (const item of value) scan(item, depth + 1, encodedDepth);
      return;
    }
    valid(object(value) && (Object.getPrototypeOf(value) === Object.prototype || Object.getPrototypeOf(value) === null));
    for (const [key, child] of Object.entries(value)) {
      valid(!credentialKey.test(key.replace(/[\s_.-]/g, '')), '包含认证字段');
      scan(key, depth + 1, encodedDepth);
      scan(child, depth + 1, encodedDepth);
    }
    // 多段富文本在渲染时会拼接，单独检查每个片段可能漏掉跨段凭证。
    for (const runs of [value.text, value.textConfig]) {
      if (Array.isArray(runs)) {
        const joined = runs.map(run => typeof run === 'string' ? run : run?.text).filter(t => typeof t === 'string').join('');
        scan(joined, depth + 1, encodedDepth);
      }
    }
  }
  scan(input, 0, 0);
}

// 只有协议规定的位置才参与解码和回写，绝不按扩展字段的末级键名猜测。
function decode(input, encodings) {
  assertSafe(input);
  function open(value, path, saved = false) {
    if (typeof value === 'string') {
      const zipped = saved && value.startsWith(compressed);
      encodings.push({ path, value, zipped });
      value = parseJson(zipped ? unpack(value) : value);
      valid(object(value) || Array.isArray(value), '序列化内容无效');
    }
    if (object(value)) valid(!['key', 'recordType', 'timestamp'].some(k => own(value, k)), '不支持数据库引用');
    if (saved) valid(Array.isArray(value) && value.length > 0, '缺少有效保存态');
    return value;
  }
  function canvas(layer, path, key) {
    if (!Array.isArray(layer?.elements)) return;
    layer.elements.forEach((element, index) => {
      if (element?.type !== 'chart') return;
      const data = element[key]?.data;
      if (object(data) && own(data, 'value')) {
        data.value = open(data.value, [...path, 'elements', index, key, 'data', 'value']);
      }
    });
  }
  // 按 JSON 快照复制，避免当前数据与 reset 副本在内存中共享引用。
  const root = open(typeof input === 'string' ? input : JSON.parse(JSON.stringify(input)), []);
  valid(object(root) || Array.isArray(root));
  if (Array.isArray(root)) root.forEach((layer, i) => canvas(layer, [i], 'attribute'));
  else {
    if (!['commonOption', 'browserData', 'editorData'].some(key => own(root, key))) canvas(root, [], 'options');
    if (own(root, 'commonOption')) {
      root.commonOption = open(root.commonOption, ['commonOption']);
      canvas(root.commonOption, ['commonOption'], 'options');
    }
    for (const key of ['browserData', 'editorData']) {
      if (!own(root, key)) continue;
      root[key] = open(root[key], [key], true);
      root[key].forEach((layer, i) => canvas(layer, [key, i], 'attribute'));
    }
  }
  return root;
}

export function decodeInput(input) {
  return decode(input, []);
}

function encode(root, encodings, paths) {
  for (const { path, value, zipped } of encodings.reverse()) {
    let next = value;
    if (paths.some(p => path.every((k, i) => p[i] === k))) {
      const json = JSON.stringify(at(root, path));
      next = zipped ? compressed + gzipSync(json).toString('base64') : json;
    }
    if (!path.length) return next;
    at(root, path.slice(0, -1))[path.at(-1)] = next;
  }
  return root;
}

function describe(input) {
  const encodings = [];
  const root = decode(input, encodings);
  valid(!(own(root, 'browserData') && own(root, 'editorData')), '存在两份保存态，无法确定编辑目标');
  const mode = own(root, 'browserData') ? 'browserData' : own(root, 'editorData') || Array.isArray(root) ? 'editorData' : 'commonOption';
  const base = own(root, mode) ? [mode] : [];
  const canvas = at(root, base);
  const saved = mode !== 'commonOption';
  const layers = saved ? canvas : [canvas];
  valid(Array.isArray(layers) && layers.length, '缺少有效保存态');
  const elements = [];
  const scopes = [root];
  layers.forEach((layer, i) => {
    valid(object(layer) && Array.isArray(layer.elements), '画布结构无效');
    scopes.push(layer);
    layer.elements.forEach((el, j) => {
      valid(object(el));
      const key = saved ? 'attribute' : 'options';
      const attr = el[key];
      const path = [...base, ...(saved ? [i] : []), 'elements', j, key];
      scopes.push(el, attr, attr?.config);
      elements.push({ el, attr, path, layer });
    });
  });
  valid(!saved || elements.length > 0, '保存态画布为空');
  const charts = elements.filter(e => e.el.type === 'chart');
  const isComposition = scopes.some(s => own(s, 'businessCompositions') &&
    (!Array.isArray(s.businessCompositions) || s.businessCompositions.length));
  const source = s => own(s, 'sourceInfo') || own(s, 'sourceBinding');
  const bound = scopes.some(source) || [root, ...layers].some(s => s.url != null && s.url !== '');
  for (const chart of charts) {
    const { attr } = chart;
    const data = attr?.data;
    const table = data?.value;
    const parts = [attr, attr?.config, data, table, table?.transposedData].filter(object);
    const active = (key, test) => parts.some(s => own(s, key) && (!Array.isArray(s[key]) || s[key].some(test)));
    chart.chartType = attr?.temp ?? attr?.chartType;
    chart.table = table;
    chart.flags = {
      hasSource: bound || parts.some(source) || !!attr?.source?.pageUrl || !!attr?.config?.source?.pageUrl ||
        [data, table, table?.transposedData].some(s => own(s, 'source')) || !!data?.url,
      hasFilters: active('columnFilters', f => f != null && (!object(f) || Object.keys(f).length > 0)),
      hasSorts: active('columnSorts', s => s !== 'NORMAL'),
      isComposition,
      hasCompressedBrowserData: encodings.some(e => e.zipped && e.path.length === 1)
    };
    chart.supported = data?.type === 'standard' && supportedTemplates.has(chart.chartType) &&
      (saved || (!own(attr.config, 'temp') && !own(attr.config, 'data'))) &&
      [attr.temp, attr.chartType].every(t => t === undefined || t === chart.chartType) &&
      !own(attr, 'spec') && !parts.some(s => s.dataTransposed === true || s.statistics?.kind != null) &&
      standard(table) && !chart.flags.hasFilters && !chart.flags.hasSorts;
  }
  return { root, encodings, mode, canvas, layers, charts, elements, isComposition, bound };
}

function standard(table) {
  return object(table) && Array.isArray(table.columns) && table.columns.length >= 2 &&
    table.columns.every(nonempty) && new Set(table.columns).size === table.columns.length &&
    (!own(table, 'columnFormats') || Array.isArray(table.columnFormats)) &&
    Array.isArray(table.data) && table.data.length > 0 && table.data.every(object);
}

function metric({ table, attr, chartType }, column) {
  const col = table.columns.indexOf(column);
  const format = table.columnFormats?.[col];
  const dimensions = ['group', 'category', 'dimension', 'series', 'label'];
  if (chartType !== 'scatter') dimensions.push('x');
  const dimension = [attr.config?.mappingSpec, attr.mappingSpec].some(mapping =>
    dimensions.some(key => [mapping?.[key]].flat().includes(column)));
  return col > 0 && !dimension &&
    (format?.dataType == null || format.dataType === 'number') && format?.timeUnit !== 'year' &&
    table.data.some(row => Number.isFinite(row[column])) &&
    table.data.every(row => row[column] == null || row[column] === '' || Number.isFinite(row[column]));
}

function chartFor(charts, elementId) {
  valid(elementId === undefined ? charts.length === 1 : nonempty(elementId), '多图需指定 elementId');
  const matches = charts.filter(c => elementId === undefined || c.el.id === elementId);
  conflict(matches.length === 1, '图表身份不唯一或不存在');
  return matches[0];
}

function checkPatch(patch) {
  valid(object(patch) && Object.keys(patch).every(k => ['elementId', 'selector', 'column', 'expectedValue', 'value'].includes(k)) &&
    object(patch.selector) && Object.keys(patch.selector).length && Object.values(patch.selector).every(scalar) &&
    nonempty(patch.column) && Number.isFinite(patch.expectedValue) && Number.isFinite(patch.value), '必须提供 selector、指标列和有限的新旧数值');
  valid(patch.expectedValue !== patch.value, '数据补丁未改变数值');
}

// 只登记写入计划，所有 selector、旧值、派生副本检查都使用原始快照。
function planCell(plan, table, path, row, column, next) {
  const { columns, data } = table;
  const col = columns.indexOf(column);
  plan.set([...path, 'data', row, column], next);
  if (own(table, 'originData')) {
    const origin = table.originData;
    shape(Array.isArray(origin) && origin.length === data.length && object(origin[row]) &&
      columns.every(k => own(data[row], k) && own(origin[row], k) && origin[row][k] === data[row][k]),
      'originData 与当前行不一致');
    plan.set([...path, 'originData', row, column], next);
  }
  for (const key of ['tableData', 'tableOriginData']) {
    if (!own(table, key)) continue;
    const matrix = table[key];
    shape(Array.isArray(matrix) && matrix.length === data.length + 1 && same(matrix[0], columns) &&
      matrix.every(r => Array.isArray(r) && r.length === columns.length) &&
      columns.every((k, i) => own(data[row], k) && matrix[row + 1][i] === data[row][k]),
      '二维表列头、行或旧值不一致');
    plan.set([...path, key, row + 1, col], next);
  }
  if (own(table, 'invalidCells')) {
    shape(Array.isArray(table.invalidCells));
    const remaining = plan.invalid.get(table)?.remaining ?? table.invalidCells;
    const filtered = remaining.filter(cell => cell?.row !== row || cell?.column !== col);
    if (filtered.length !== remaining.length) plan.invalid.set(table, { path: [...path, 'invalidCells'], remaining: filtered });
  }
}

function planData(plan, chart, patch, selectors) {
  const { column, expectedValue, value } = patch;
  const { table } = chart;
  const { data, columns } = table;
  const selector = Object.entries(patch.selector);
  const col = columns.indexOf(column);
  shape(!selectors.has(column) && selector.every(([k]) => columns.includes(k)) && metric(chart, column),
    '只允许修改已确认的数值指标列');
  const matches = data.flatMap((r, i) => selector.every(([k, v]) => own(r, k) && r[k] === v) ? [i] : []);
  conflict(matches.length === 1, 'selector 未唯一命中一行');
  const row = matches[0];
  conflict(data[row][column] === expectedValue, '单元格旧值不匹配');
  const path = [...chart.path, 'data', 'value'];
  planCell(plan, table, path, row, column, value);
  if (own(table, 'transposedData')) {
    const t = table.transposedData;
    const first = columns[0];
    const keys = data.map(r => r[first]);
    const rowKey = keys[row];
    shape(standard(t) && !own(t, 'transposedData') && same(t.columns, [first, ...keys]) &&
      t.data.length === columns.length - 1 && t.data.every((r, i) => r[first] === columns[i + 1] &&
        keys.every((k, j) => own(r, k) && r[k] === data[j][columns[i + 1]])), '转置矩阵与当前数据不一致');
    planCell(plan, t, [...path, 'transposedData'], col - 1, rowKey, value);
  }
  return { elementId: nonempty(chart.el.id) ? chart.el.id : null, rowIndex: row, column, expectedValue, value };
}

// 保存态从 attribute 读取，初始化配置同时支持 options 和 options.config。
// 找得到的文案都参与复核，只有具备明确身份的受支持叶子才允许修改。
function collectTexts({ elements }, targets) {
  const texts = [];
  for (const element of elements) {
    const { el, attr, path, layer } = element;
    if (!object(attr)) continue;
    const chart = el.type === 'chart' ? element : undefined;
    if (chart ? !targets.includes(chart) : !targets.some(c => c.layer === layer)) continue;
    const add = (identity, text, leaf, editable, extra = {}) => {
      if (typeof text === 'string') texts.push({
        info: { ...identity, elementId: nonempty(el.id) ? el.id : null, text, editable: !!editable },
        chart, layer, path: leaf, ...extra
      });
    };
    function runs(identity, value, leaf, editable, mirror) {
      if (!Array.isArray(value)) return add(identity, value, leaf, editable);
      const group = value.map(run => object(run) ? run.text : run);
      group.forEach((text, i) => {
        const runPath = [...leaf, i, ...(object(value[i]) ? ['text'] : [])];
        add({ ...identity, segmentIndex: i }, text, runPath, editable && group.every(t => typeof t === 'string'),
          { group, mirror });
      });
    }
    if (el.type === 'text' || el.type === 'callout') {
      const nested = object(attr.text);
      const block = nested ? attr.text : attr;
      const base = nested ? [...path, 'text'] : path;
      const identity = { kind: 'element' };
      if (Array.isArray(block.textConfig) && block.textConfig.length) {
        const mirror = own(block, 'text') ? { path: [...base, 'text'], text: block.text } : undefined;
        runs(identity, block.textConfig, [...base, 'textConfig'], nonempty(el.id), mirror);
      } else {
        runs(identity, block.text, [...base, 'text'], nonempty(el.id));
      }
      continue;
    }
    if (!chart) continue;
    // 扫描只读标注、富文本、子标题等，避开 target、颜色、位置和布局元数据。
    function scan(node, base, identity, skip) {
      if (!node || typeof node !== 'object') return;
      for (const [key, child] of Object.entries(node)) {
        if (node === skip && key === 'text') continue;
        const leaf = [...base, Array.isArray(node) ? Number(key) : key];
        if (/^(text|subtext|textConfig|label|title|content|name|description)$/i.test(key) &&
            (typeof child === 'string' || Array.isArray(child) && child.every(x => typeof (x?.text ?? x) === 'string'))) {
          runs(identity, child, leaf, false);
        } else if (!['layout', 'target', 'style'].includes(key)) scan(child, leaf, identity, skip);
      }
    }
    for (const [config, base] of [[attr, path], [attr.config, [...path, 'config']]]) {
      if (!object(config)) continue;
      const models = config.modelSpec ?? [];
      shape(Array.isArray(models), '无法识别 modelSpec');
      models.forEach((model, i) => {
        if (model?.specKey !== 'title') return;
        const identity = { kind: 'title', modelId: nonempty(model.id) ? model.id : null };
        const spec = model.spec;
        const leaf = [...base, 'modelSpec', i, 'spec'];
        const editable = identity.modelId && models.filter(m => m?.id === model.id).length === 1;
        if (object(spec?.text)) scan(spec, leaf, identity);
        else {
          runs(identity, spec?.text, [...leaf, 'text'], editable);
          scan(spec, leaf, identity, spec);
        }
      });
      const markers = config.marker ?? {};
      const kinds = ['markPoint', 'markLine', 'markArea', 'quadrant'];
      const allMarkers = kinds.flatMap(k => markers[k] ?? []);
      for (const kind of kinds) {
        const list = markers[kind];
        if (!list) continue;
        const markerPath = [...base, 'marker', kind];
        if (!Array.isArray(list)) {
          scan(list, markerPath, { kind });
          continue;
        }
        list.forEach((entry, i) => {
          const markerId = nonempty(entry?.id) ? entry.id : null;
          const identity = { kind: 'marker', markerId };
          const item = entry?.itemContent;
          const plain = kind === 'markPoint' && item?.type === 'text' && item.text?.type === 'text' &&
            typeof item.text.text === 'string';
          if (plain) add(identity, item.text.text, [...markerPath, i, 'itemContent', 'text', 'text'],
            markerId && allMarkers.filter(m => m?.id === markerId).length === 1);
          scan(entry, [...markerPath, i], identity, plain ? item.text : undefined);
        });
      }
      for (const kind of ['trendLine', 'partitionArea']) scan(config[kind], [...base, kind], { kind });
    }
  }
  return texts;
}

function summary(chart) {
  const { table, flags, supported, chartType, el } = chart;
  const columns = Array.isArray(table?.columns) ? table.columns.filter(nonempty) : [];
  const data = Array.isArray(table?.data) ? table.data.filter(object).map(row => Object.fromEntries(
    columns.filter(k => !['layout', 'originData', 'tableData', 'transposedData'].includes(k) &&
      own(row, k) && (scalar(row[k]) || row[k] === null)).map(k => [k, row[k]])
  )) : [];
  const rows = Array.isArray(table?.rows) ? table.rows.filter(scalar) : data.map(row => row[columns[0]] ?? null);
  return {
    elementId: nonempty(el.id) ? el.id : null, chartType: nonempty(chartType) ? chartType : null,
    columns, rows, data, ...flags,
    editable: supported && !flags.hasSource && !flags.isComposition && columns.some(k => metric(chart, k))
  };
}

export function inspectData(input) {
  const state = describe(input);
  const result = { status: 'INSPECTED', mode: state.mode, charts: state.charts.map(summary),
    texts: collectTexts(state, state.charts).map(t => t.info) };
  assertSafe(result);
  return result;
}

function planText(plan, state, texts, targets, patches) {
  const covered = new Set();
  const mirrors = new Map();
  for (const patch of patches) {
    valid(object(patch) && ['title', 'element', 'marker'].includes(patch.kind) &&
      typeof patch.expectedText === 'string' && typeof patch.value === 'string', '文案补丁无效');
    valid(patch.expectedText !== patch.value, '文案补丁未改变内容');
    const { kind, elementId, segmentIndex } = patch;
    const id = kind === 'title' ? 'modelId' : kind === 'marker' ? 'markerId' : 'elementId';
    valid(nonempty(patch[id]) && (segmentIndex === undefined ||
      kind !== 'marker' && Number.isInteger(segmentIndex) && segmentIndex >= 0) &&
      Object.keys(patch).every(k => ['kind', id, 'elementId', 'segmentIndex', 'expectedText', 'value'].includes(k)));
    if (kind === 'element') {
      conflict(state.elements.filter(e => e.el.id === elementId).length === 1, '画布文本身份不唯一');
    } else {
      conflict(targets.includes(chartFor(state.charts, elementId)), '文案不属于目标图表');
    }
    const matches = texts.filter(({ info }) => info.editable && info.kind === kind && info[id] === patch[id] &&
      (elementId === undefined || info.elementId === elementId) &&
      (segmentIndex === undefined || info.segmentIndex === segmentIndex));
    conflict(matches.length === 1 && matches[0].info.text === patch.expectedText, '文案身份或旧值不匹配');
    const leaf = matches[0];
    plan.set(leaf.path, patch.value);
    covered.add(leaf);
    if (leaf.mirror) {
      const { mirror, group } = leaf;
      shape(mirror.text === group.join(''), '画布文本与富文本内容不一致');
      if (!mirrors.has(mirror)) mirrors.set(mirror, group.slice());
      mirrors.get(mirror)[leaf.info.segmentIndex] = patch.value;
    }
  }
  for (const [mirror, runs] of mirrors) plan.set(mirror.path, runs.join(''));
  return covered;
}

const divisors = new Map([
  ['CN_W', 1e4], ['CN_Y', 1e8], ['CN_K', 1e3], ['CN_BW', 1e6], ['CN_QW', 1e7],
  ['K', 1e3], ['M', 1e6], ['B', 1e9]
]);
const displayFormats = [1, 2].map(maximumFractionDigits =>
  new Intl.NumberFormat('en-US', { useGrouping: false, maximumFractionDigits }));

function previousValues({ chart, patch }) {
  const { columns, columnFormats } = chart.table;
  const format = columnFormats?.[columns.indexOf(patch.column)]?.dataFormat;
  const values = [patch.expectedValue];
  function addScaled(value) {
    values.push(value, ...displayFormats.map(formatter => Number(formatter.format(value))));
  }
  if (divisors.has(format?.unit)) addScaled(patch.expectedValue / divisors.get(format.unit));
  if (format?.unit === 'percent' || format?.dataType === 'percent') addScaled(patch.expectedValue * 100);
  if (format?.unit === 'permil' || format?.dataType === 'permil') addScaled(patch.expectedValue * 1000);
  return { chart, values };
}

// 先拼接富文本再定位命中区间，避免漏掉跨分段的“1,” + “200”或“最” + “高”。
function affected(texts, resolved) {
  const previous = resolved.map(previousValues);
  const pattern = /增长|下降|同比|环比|最高|最低|峰值|第一|第二|排名|新高|新低|占比|差额|%|pp|百分点|CAGR|[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:e[+-]?\d+)?/gi;
  return texts.filter(({ chart, layer, group, info }) => {
    const text = group ? group.join('') : info.text;
    const start = group ? group.slice(0, info.segmentIndex).join('').length : 0;
    for (const match of text.matchAll(pattern)) {
      if (match.index >= start + info.text.length || match.index + match[0].length <= start) continue;
      const number = Number(match[0].replaceAll(',', ''));
      if (previous.some(({ chart: target, values }) => (chart ? chart === target : layer === target.layer) &&
          (Number.isNaN(number) || values.some(v => Math.abs(number - v) <= Math.abs(v) * Number.EPSILON)))) return true;
    }
    return false;
  });
}

export function patchData(input, patches, { textPatches = [], allowUnreviewedTexts = false } = {}) {
  valid(Array.isArray(patches) && patches.length && Array.isArray(textPatches) && typeof allowUnreviewedTexts === 'boolean');
  assertSafe([patches, textPatches]);
  const state = describe(input);
  const { root, charts, encodings } = state;
  if (state.isComposition) fail('RUNTIME_REQUIRED', '组合图表需使用编辑器');
  if (state.bound || charts.some(c => c.flags.hasSource)) fail('SOURCE_BOUND', '存在数据来源绑定');
  shape(charts.length, '未找到图表');
  const writes = new Map();
  const plan = {
    invalid: new Map(),
    set(path, value) {
      const key = JSON.stringify(path);
      conflict(!writes.has(key), '重复或冲突的补丁目标');
      writes.set(key, { path, value });
    }
  };
  const selectors = new Map();
  const resolved = patches.map(patch => {
    checkPatch(patch);
    const chart = chartFor(charts, patch.elementId);
    shape(chart.supported, '不支持该模板或表格配置');
    if (!selectors.has(chart)) selectors.set(chart, new Set());
    for (const key of Object.keys(patch.selector)) selectors.get(chart).add(key);
    return { chart, patch };
  });
  const appliedPreview = resolved.map(({ chart, patch }) => planData(plan, chart, patch, selectors.get(chart)));
  for (const { path, remaining } of plan.invalid.values()) plan.set(path, remaining);
  const targets = [...selectors.keys()];
  const texts = collectTexts(state, targets);
  const covered = planText(plan, state, texts, targets, textPatches);
  const pending = affected(texts, resolved).filter(t => !covered.has(t));
  const affectedTexts = pending.map(t => t.info);
  assertSafe({ affectedTexts, appliedPreview });
  if (pending.length && !allowUnreviewedTexts) return { status: 'NEEDS_TEXT_REVIEW', affectedTexts, appliedPreview };

  const allowedPaths = [];
  for (const { path, value } of writes.values()) {
    at(root, path.slice(0, -1))[path.at(-1)] = value;
    allowedPaths.push(path);
  }
  const exportInput = structuredClone(state.canvas);
  const output = encode(root, encodings, allowedPaths);
  assertSafe(output);
  assertSafe(exportInput);
  assertSafe(allowedPaths);
  return { status: 'PATCHED', output, exportInput, allowedPaths, appliedPreview, affectedTexts };
}

// renameSync 本身会覆盖已有文件。先将临时文件封存，再用排他硬链接发布，
// 避免检查和发布之间的抢写。第二份发布失败时只回收本次创建的同一 inode。
function writeOutputs(entries) {
  valid(entries.every(([path]) => !lstatSync(path, { throwIfNoEntry: false })), '输出文件已存在');
  const staged = [];
  const published = [];
  try {
    for (const [path, value] of entries) {
      const temp = join(dirname(path), '.patch-' + randomUUID());
      const file = { path, temp };
      const fd = openSync(temp, 'wx', 0o600);
      staged.push(file);
      try {
        writeFileSync(fd, JSON.stringify(value) + '\n');
      } finally {
        closeSync(fd);
      }
      renameSync(temp, temp + '.ready');
      file.temp += '.ready';
    }
    for (const file of staged) {
      linkSync(file.temp, file.path);
      published.push(file);
    }
  } catch {
    for (const { path, temp } of published) {
      const current = lstatSync(path, { throwIfNoEntry: false });
      const source = lstatSync(temp);
      if (current?.ino === source.ino && current.dev === source.dev) unlinkSync(path);
    }
    fail('INVALID_INPUT', '输出文件已存在或无法安全写入');
  } finally {
    for (const { temp } of staged) unlinkSync(temp);
  }
}

function main(argv) {
  const args = new Map();
  while (argv.length) {
    const flag = argv.shift();
    valid(!args.has(flag));
    if (['--inspect', '--allow-unreviewed-texts'].includes(flag)) args.set(flag, true);
    else {
      valid(['--input', '--output', '--patches', '--text-patches', '--export-input'].includes(flag) &&
        nonempty(argv[0]) && !argv[0].startsWith('--'), '参数无效');
      args.set(flag, argv.shift());
    }
  }
  const read = file => parseJson(readFileSync(file, 'utf8'));
  const json = arg => arg.startsWith('@') ? read(arg.slice(1)) : parseJson(arg);
  valid(args.has('--input'), '缺少 --input');
  const input = read(args.get('--input'));
  if (args.has('--inspect')) {
    valid(args.size === 2);
    return inspectData(input);
  }
  valid(args.has('--output') && args.has('--patches'), '缺少 --output 或 --patches');
  const files = ['--input', '--output', '--export-input'].filter(k => args.has(k)).map(k => resolve(args.get(k)));
  valid(new Set(files).size === files.length, '输入输出路径重复');
  const { status, output, exportInput, appliedPreview, affectedTexts } = patchData(input, json(args.get('--patches')), {
    textPatches: json(args.get('--text-patches') ?? '[]'),
    allowUnreviewedTexts: args.has('--allow-unreviewed-texts')
  });
  if (status === 'PATCHED') {
    const entries = [[files[1], output]];
    if (files[2]) {
      shape(!Array.isArray(exportInput) || exportInput.length === 1, '图片导出只支持单画布');
      entries.push([files[2], exportInput]);
    }
    writeOutputs(entries);
  }
  return { status, affectedTexts, appliedPreview };
}

// 软链挂载时 argv 保留入口路径，ESM 模块 URL 可能已经解析到真实目录。
export function sameEntry(argv1, metaUrl) {
  if (!argv1) return false;
  const entry = fileURLToPath(metaUrl);
  try {
    return realpathSync(argv1) === realpathSync(entry);
  } catch {
    return resolve(argv1) === resolve(entry);
  }
}

if (sameEntry(process.argv[1], import.meta.url)) {
  try {
    const result = main(process.argv.slice(2));
    console.log(JSON.stringify(result));
    process.exitCode = result.status === 'NEEDS_TEXT_REVIEW' ? 2 : 0;
  } catch (error) {
    console.log(JSON.stringify(error.status ? { status: error.status, message: error.message } :
      { status: 'INVALID_INPUT', message: '无法处理输入或输出文件' }));
    process.exitCode = 1;
  }
}

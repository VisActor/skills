#!/usr/bin/env node
import { execFile } from 'node:child_process';
import { createHash, randomUUID } from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import { assertSafe, decodeInput, inspectData, parseJson, patchData, sameEntry } from './patch-data.mjs';

const ISV = 'blk_67add0469786801c34ce1a4e';
const object = x => x !== null && typeof x === 'object' && !Array.isArray(x);
const nonempty = x => typeof x === 'string' && x.trim().length > 0;
const validId = id => typeof id === 'string' && /^[a-zA-Z0-9][a-zA-Z0-9_-]*$/.test(id);
const canonical = value => JSON.stringify(value, (_, item) =>
  object(item) ? Object.fromEntries(Object.keys(item).sort().map(key => [key, item[key]])) : item
);
const hash = value => createHash('sha256').update(canonical(value)).digest('hex');

class CardError extends Error {
  constructor(message, status = 'INVALID_INPUT') {
    super(message);
    this.status = status;
  }
}
function check(ok, message, status) {
  if (!ok) throw new CardError(message, status);
}

export function parseDocId(value) {
  if (validId(value)) return value;
  let url;
  try {
    url = new URL(value);
  } catch {
    throw new CardError('需要 Docx URL 或 document_id');
  }
  const id = url.pathname.match(/^\/docx\/([a-zA-Z0-9_-]+)\/?$/)?.[1];
  check(url.protocol === 'https:' && validId(id), '需要 HTTPS Docx URL 或 document_id');
  return id;
}

// 只投影已确认的宿主实例字段。先检查所有编码层，再移除评论元数据。
function project(value, candidate = false) {
  const source = typeof value === 'string' ? parseJson(value) : value;
  check(object(source) && ['commonOption', 'browserData'].some(key => Object.hasOwn(source, key)),
    '卡片缺少完整图表 record');
  check(!Object.hasOwn(source, 'editorData'), '飞书卡片不支持 editorData');
  const record = { ...source };
  const removedRuntimeFields = [];
  if (Object.hasOwn(record, 'aeolusToken')) {
    check(typeof record.aeolusToken === 'string', '未知会话凭证格式');
    delete record.aeolusToken;
    removedRuntimeFields.push('aeolusToken');
  }
  const decoded = decodeInput(record);
  check([undefined, '2.11.0', '2.12.0'].includes(record.dataVersion), '不支持该 dataVersion', 'RUNTIME_REQUIRED');
  check(candidate || !Object.hasOwn(record, 'comment') || Object.hasOwn(record, 'commentData'),
    '旧卡缺少 commentData，无法确认评论为空');
  for (const key of ['comment', 'commentData']) {
    if (!Object.hasOwn(record, key)) continue;
    const field = record[key];
    check(object(field) && Object.keys(field).length === 1 &&
      (key === 'comment' ? nonempty(field.id) : Array.isArray(field.comments) && field.comments.length === 0),
      '存在评论或无法确认的评论元数据，不能迁移');
    delete record[key];
    delete decoded[key];
    removedRuntimeFields.push(key);
  }
  return { record, decoded, removedRuntimeFields };
}

export function projectRecordForReplacement(value) {
  const { record, removedRuntimeFields } = project(value);
  return { record, removedRuntimeFields };
}

function isChartCard(block) {
  return block?.block_type === 40 && block.add_ons?.component_type_id === ISV;
}

function readCard(block, candidate = false) {
  check(isChartCard(block), '仅支持正式 ISV 图表助手卡片');
  check(validId(block.block_id) && nonempty(block.add_ons.record) &&
    (block.children === undefined || (Array.isArray(block.children) && block.children.length === 0)),
    '需要无子块且含完整 record 的图表卡片');
  assertSafe(block.block_id);
  const source = parseJson(block.add_ons.record);
  const projection = project(source, candidate);
  // 与计划对比时忽略已验证的空槽位，连续回读同一块时仍核对槽位身份。
  const record = { ...projection.decoded, comment: source.comment, commentData: source.commentData };
  const blockHash = hash({ ...block, add_ons: { ...block.add_ons, record } });
  return { ...projection, blockHash };
}

// 只允许计划内的标量修改和 invalidCells 清理。不能用序列化后的整段字符串充当白名单。
export function assertAllowedDiff(before, after, allowedPaths) {
  assertSafe(allowedPaths);
  const allowed = new Set(allowedPaths.map(canonical));
  function visit(a, b, keys) {
    if (a === b) return true;
    if (allowed.has(canonical(keys))) {
      if (keys.at(-1) === 'invalidCells' && Array.isArray(a) && Array.isArray(b)) {
        // 只清除同一张表内、计划明确授权且已写入新数值的坐标。
        const base = keys.slice(0, -1);
        const table = base.reduce((node, key) => node[key], before);
        const next = base.reduce((node, key) => node[key], after);
        const remaining = a.filter(cell => {
          const { row, column } = cell ?? {};
          if (!Number.isInteger(row) || row < 0 || !Number.isInteger(column) || column < 1) return true;
          const name = table.columns?.[column];
          if (typeof name !== 'string' || !allowed.has(canonical([...base, 'data', row, name]))) return true;
          const previous = table.data?.[row]?.[name];
          const value = next.data?.[row]?.[name];
          return !Number.isFinite(previous) || !Number.isFinite(value) || previous === value;
        });
        return canonical(remaining) === canonical(b);
      }
      return (typeof a === 'string' && typeof b === 'string') || (Number.isFinite(a) && Number.isFinite(b));
    }
    if (Array.isArray(a) && Array.isArray(b))
      return a.length === b.length && a.every((item, i) => visit(item, b[i], [...keys, i]));
    return object(a) && object(b) && Object.keys(a).length === Object.keys(b).length &&
      Object.keys(a).every(key => Object.hasOwn(b, key) && visit(a[key], b[key], [...keys, key]));
  }
  check(visit(before, after, []), '存在未授权的字段变化', 'CONFLICT');
}

function deniedHttpStatus(item) {
  if (!item) return;
  const status = [item.code, item.httpStatus, item.http_status, item.httpStatusCode, item.http_status_code, item.statusCode,
    item.status_code, item.status, item.response?.status].find(code => [401, 403, '401', '403'].includes(code));
  if (status) return Number(status);
  const match = typeof item.message === 'string' && item.message.match(/\bHTTP(?:\/\d(?:\.\d)?)?\s*[:=]?\s*(401|403)\b/i);
  if (match) return Number(match[1]);
}

function explicitDenial(item) {
  return item?.platformCode != null || deniedHttpStatus(item) !== undefined;
}

function larkFailure(error, result) {
  const failure = new CardError('飞书命令未确认成功', 'LARK_ERROR');
  const code = result?.error?.platformCode ?? result?.platformCode ?? error?.platformCode ??
    result?.error?.code ?? result?.code;
  if (Number.isSafeInteger(code)) failure.platformCode = code;
  if (error?.killed || error?.timeout) failure.timeout = true;
  const sources = [error, result, result?.error];
  const httpStatus = sources.map(deniedHttpStatus).find(Boolean);
  if (httpStatus) failure.httpStatus = httpStatus;
  // 即使 CLI 同时报错，也不能把明确的身份响应当作缺少命令。
  if (httpStatus || sources.some(item => item?.platformCode != null) || failure.platformCode !== undefined || error?.hasIdentityResult === true ||
      object(result?.identities) || result?.available === false) {
    failure.hasIdentityResult = true;
  }
  const message = result?.error?.message;
  if (!failure.hasIdentityResult && !failure.timeout &&
      (error?.unknownCommand === true || (typeof message === 'string' && /unknown command/i.test(message)))) {
    failure.unknownCommand = true;
  }
  return failure;
}

// 原始 CLI 输出只在内存解析，命令行不携带 record。
export function runLark(argv, input) {
  return new Promise((resolve, reject) => {
    const child = execFile('lark-cli', argv, {
      encoding: 'utf8', timeout: 30000, maxBuffer: 20 * 1024 * 1024,
      env: { ...process.env, LARKSUITE_CLI_NO_UPDATE_NOTIFIER: '1', LARKSUITE_CLI_NO_SKILLS_NOTIFIER: '1' }
    },
      (error, stdout, stderr) => {
        let result;
        try { result = parseJson(stdout || stderr); } catch { /* 不透传原文 */ }
        if (error || !result || result.ok === false) reject(larkFailure(error, result));
        else resolve(result);
      });
    child.stdin.on('error', () => {});
    child.stdin.end(input);
  });
}

async function bindIdentity(as, send) {
  // auth status 返回所有身份，顶层 identity 仅表示默认身份。已有身份表时禁止回退绕过校验。
  let identity;
  let authMissing = false;
  try {
    identity = await send(['auth', 'status', '--json']);
  } catch (error) {
    if (error.hasIdentityResult) throw error;
    authMissing = error.unknownCommand === true;
  }
  const modern = object(identity?.identities);
  if (!modern) {
    try {
      identity = await send(['whoami', '--as', as]);
    } catch (error) {
      // 只有裁剪版同时缺少两条命令时才允许按 API 身份绑定。
      if (!authMissing || error.hasIdentityResult || error.unknownCommand !== true) throw error;
      const binding = { transport: 'lark-cli-api', as };
      if (as === 'user') {
        const info = await send(['api', 'GET', '/open-apis/authen/v1/user_info', '--as', as, '--json'])
          .catch(() => null);
        if (info?.ok === true && nonempty(info.data?.open_id)) binding.principal = info.data.open_id;
      }
      return { identityHash: hash(binding), principalVerified: nonempty(binding.principal) };
    }
  }
  const { brand, appId, profile } = identity;
  const selected = modern ? identity.identities[as] : identity;
  const principal = as === 'user' ? (modern ? selected?.openId : identity.onBehalfOf?.openId) : appId;
  check(selected?.available === true && ['lark', 'feishu'].includes(brand) && nonempty(principal) && nonempty(appId),
    '无法确认当前 CLI 身份');
  return { identityHash: hash({ as, brand, appId, profile, principal }), principalVerified: true };
}

async function connect(as, run) {
  async function send(argv, input) {
    let result;
    try {
      result = await run(argv, input);
    } catch (error) {
      throw larkFailure(error);
    }
    if (!result || result.ok === false || result.available === false || explicitDenial(result) ||
        explicitDenial(result.error) || (Number.isInteger(result.code) && result.code !== 0))
      throw larkFailure(null, result);
    if (argv[0] !== 'auth') check(result.identity === as, 'CLI 返回身份不一致');
    return result;
  }
  return {
    ...await bindIdentity(as, send),
    async verifyIdentity(expectedHash) {
      const current = await bindIdentity(as, send);
      check(current.principalVerified && current.identityHash === expectedHash,
        '写入前无法确认 CLI 操作主体与回执一致', 'CONFLICT');
    },
    async call(doc, method, suffix, params = {}, body) {
      const argv = ['api', method, `/open-apis/docx/v1/documents/${doc}${suffix}`, '--as', as, '--json',
        '--params', JSON.stringify(params)];
      if (body) argv.push('--data', '-');
      const response = await send(argv, body && JSON.stringify(body));
      check(response.ok === true, '无法确认飞书操作结果', 'LARK_ERROR');
      return response.data;
    }
  };
}

// 固定同一版本读取，并在读取前后检查最新 revision。revision 不能提供服务端 CAS。
async function readStable(client, doc, read, expectedRevision) {
  async function latest() {
    const { document } = await client.call(doc, 'GET', '');
    check(Number.isSafeInteger(document?.revision_id) && document.revision_id > 0 &&
      (document.document_id === undefined || document.document_id === doc), '文档身份或版本无效');
    return document.revision_id;
  }
  const revision = await latest();
  check(expectedRevision === undefined || revision === expectedRevision, '文档版本偏离预期', 'CONFLICT');
  const get = (suffix, params) => client.call(doc, 'GET', suffix, { document_revision_id: revision, ...params });
  async function block(id) {
    check(validId(id), '无效的 block ID');
    const result = await get('/blocks/' + id);
    check(result?.block?.block_id === id, '回读 block 身份不一致');
    return result.block;
  }
  const result = await read({ revision, get, block });
  check((await latest()) === revision, '读取期间文档版本发生变化', 'CONFLICT');
  return result;
}

async function inspect(client, doc, id) {
  return readStable(client, doc, async ({ revision, get, block }) => {
    const cards = [];
    const summary = { status: 'INSPECTED', documentId: doc, revision };
    function add(item) {
      const { record, removedRuntimeFields } = readCard(item);
      const details = inspectData(record);
      cards.push({ blockId: item.block_id, removedRuntimeFields, ...details });
    }
    if (id) add(await block(id));
    else {
      const seen = new Set();
      let page;
      do {
        const data = await get('/blocks', { page_size: 500, ...(page && { page_token: page }) });
        check(Array.isArray(data?.items), '文档块列表无效');
        for (const item of data.items) if (isChartCard(item)) add(item);
        page = data.has_more && data.page_token;
        check(!data.has_more || (nonempty(page) && !seen.has(page)), '分页信息不完整或重复');
        seen.add(page);
      } while (page);
    }
    if (cards.length === 1) return { ...summary, ...cards[0] };
    return { ...summary, cards: cards.map(({ blockId, mode, charts }) => ({
      blockId, mode, charts: charts.map(({ elementId, chartType, data, editable }) => ({
        elementId, chartType, rowCount: data.length, editable
      }))
    })) };
  });
}

function validateParent(parent, childId) {
  const children = parent.children;
  check(Array.isArray(children) && children.every(validId) && new Set(children).size === children.length,
    '父块 children 不完整或重复', 'CONFLICT');
  const index = children.indexOf(childId);
  check(index >= 0, '父块中找不到目标卡片', 'CONFLICT');
  return index;
}

async function locked(file, action) {
  const lock = file + '.lock';
  let fd;
  try {
    fd = fs.openSync(lock, 'wx', 0o600);
  } catch {
    throw new CardError('无法取得回执独占锁，先核实进程及回执状态');
  }
  function ownsLock() {
    const owned = fs.fstatSync(fd, { bigint: true });
    const current = fs.lstatSync(lock, { bigint: true, throwIfNoEntry: false });
    return current?.ino === owned.ino && current.dev === owned.dev;
  }
  function assertLock() {
    check(ownsLock(), '回执锁已丢失或被替换，停止写入', 'CONFLICT');
  }
  try {
    fs.writeFileSync(fd, JSON.stringify({ pid: process.pid }));
    return await action(assertLock);
  } finally {
    try {
      if (ownsLock()) fs.unlinkSync(lock);
    } finally {
      fs.closeSync(fd);
    }
  }
}

// 回执不落原始块、record 或身份信息；每次远端写入前先持久化待确认阶段。
function save(file, job, first = false) {
  assertSafe(job.allowedPaths);
  const tmp = file + '.' + randomUUID() + '.tmp';
  const fd = fs.openSync(tmp, 'wx', 0o600);
  try {
    try {
      fs.writeFileSync(fd, JSON.stringify({ ...job, checksum: hash(job) }, null, 2));
      fs.fsyncSync(fd);
    } finally {
      fs.closeSync(fd);
    }
    // 首次用 wx 临时文件和排他硬链接发布，避免 rename 覆盖准备期间抢先创建的同名回执。
    if (first) fs.linkSync(tmp, file);
    else fs.renameSync(tmp, file);
    const directory = fs.openSync(path.dirname(file), 'r');
    try { fs.fsyncSync(directory); } finally { fs.closeSync(directory); }
  } finally {
    if (fs.existsSync(tmp)) fs.unlinkSync(tmp);
  }
}

function restore(file, client) {
  check(fs.lstatSync(file).isFile(), '需提供普通回执文件');
  const { checksum, ...job } = parseJson(fs.readFileSync(file, 'utf8'));
  const { createClientToken, deleteClientToken, removedRuntimeFields, ...fields } = job;
  const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
  check(hash(job) === checksum && job.version === 1 &&
    [job.documentId, job.oldBlockId, job.parentId].every(validId) &&
    (job.newBlockId === undefined || validId(job.newBlockId)) && Array.isArray(job.allowedPaths) &&
    Array.isArray(removedRuntimeFields) && removedRuntimeFields.every(k =>
      ['aeolusToken', 'comment', 'commentData'].includes(k)) &&
    ['CREATE_PENDING', 'VERIFY_CANDIDATE', 'BEFORE_DELETE', 'DELETE_PENDING', 'REPLACED'].includes(job.phase) &&
    uuid.test(createClientToken) && uuid.test(deleteClientToken) && createClientToken !== deleteClientToken,
    '回执损坏或不受支持');
  // 已分别按 UUID 和投影字段枚举验证，其他字段（含 allowedPaths）统一扫描。
  assertSafe(fields);
  check(job.identityHash === client.identityHash, '回执绑定的 CLI 身份已变化');
  return job;
}

function summary(job) {
  return {
    phase: job.phase, documentId: job.documentId, oldBlockId: job.oldBlockId,
    newBlockId: job.newBlockId ?? null, removedRuntimeFields: job.removedRuntimeFields,
    candidateHash: job.candidateHash, atomicRevisionCheck: false
  };
}

async function prepare(client, args) {
  const { doc, block: oldBlockId } = args;
  const { revision, old, parent, index } = await readStable(client, doc, async ({ revision, block }) => {
    const original = await block(oldBlockId);
    const old = readCard(original);
    assertSafe(original.parent_id);
    check(original.parent_id !== oldBlockId, '旧卡父块无效');
    const parent = await block(original.parent_id);
    return { revision, old, parent, index: validateParent(parent, oldBlockId) };
  });
  const plan = patchData(old.record, args.patches, {
    textPatches: args['text-patches'], allowUnreviewedTexts: args['allow-unreviewed-texts']
  });
  if (plan.status === 'NEEDS_TEXT_REVIEW') return plan;
  check(plan.status === 'PATCHED', '改数计划未通过');
  const candidate = decodeInput(plan.output);
  assertAllowedDiff(old.decoded, candidate, plan.allowedPaths);
  const candidateHash = hash(candidate);
  check(hash(old.decoded) !== candidateHash, '没有实际变更，拒绝换卡');
  const job = {
    version: 1, phase: 'CREATE_PENDING', identityHash: client.identityHash,
    documentId: doc, oldBlockId, parentId: parent.block_id, index,
    oldHash: old.blockHash, parentHash: hash(parent), candidateHash, allowedPaths: plan.allowedPaths,
    removedRuntimeFields: old.removedRuntimeFields, createRevision: revision,
    createClientToken: randomUUID(), deleteClientToken: randomUUID()
  };
  return { job, candidate: plan.output };
}

async function create(client, file, job, candidate, assertLock) {
  await client.verifyIdentity(job.identityHash);
  assertLock();
  save(file, job, true);
  assertLock();
  const response = await client.call(job.documentId, 'POST', `/blocks/${job.parentId}/children`,
    { document_revision_id: job.createRevision, client_token: job.createClientToken },
    { index: job.index, children: [{ block_type: 40, add_ons: { component_type_id: ISV, record: JSON.stringify(candidate) } }] });
  check(response?.children?.length === 1 && validId(response.children[0].block_id),
    '未确认唯一候选卡 ID，只能用原回执核对');
  assertSafe(response.children[0].block_id);
  assertLock();
  job.newBlockId = response.children[0].block_id;
  job.phase = 'VERIFY_CANDIDATE';
  save(file, job);
}

// 即使创建超时，也只能从原父位置恢复唯一候选。移除该 ID 后父块必须与原快照完全一致。
async function verify(client, job, deleted = false) {
  const expectedRevision = job.createRevision + (deleted ? 2 : 1);
  const result = await readStable(client, job.documentId, async ({ block, revision }) => {
    const parent = await block(job.parentId);
    const id = job.newBlockId ?? parent.children?.[job.index];
    check(validId(id) && id !== job.oldBlockId && validateParent(parent, id) === job.index,
      '无法确认原位唯一候选卡', 'CONFLICT');
    const children = [...parent.children];
    children.splice(job.index, 1, ...(deleted ? [job.oldBlockId] : []));
    check(hash({ ...parent, children }) === job.parentHash, '父块或兄弟顺序已变化', 'CONFLICT');
    assertSafe(id);
    job.newBlockId = id;
    const candidate = await block(id);
    check(candidate.parent_id === job.parentId, '候选卡父块不一致', 'CONFLICT');
    const next = readCard(candidate, true);
    check(hash(next.decoded) === job.candidateHash, '候选卡完整 record 与计划不一致', 'CONFLICT');
    check(!job.newHash || next.blockHash === job.newHash, '候选卡在验证后发生变化', 'CONFLICT');
    if (deleted) {
      try {
        await block(job.oldBlockId);
        throw new CardError('旧卡仍存在，不重复删除', 'CONFLICT');
      } catch (error) {
        // 403、裸 404、超时或仅移出父节点都不能证明删除。
        if (error.timeout || error.httpStatus === 403 || error.httpStatus === 401 ||
            ![1770002, 1770003].includes(error.platformCode)) throw error;
      }
      return { next };
    }
    const old = readCard(await block(job.oldBlockId));
    check(old.blockHash === job.oldHash, '旧卡已变化，保留两卡', 'CONFLICT');
    assertAllowedDiff(old.decoded, next.decoded, job.allowedPaths);
    const oldIndex = validateParent(parent, job.oldBlockId);
    return { revision, oldIndex, next };
  }, expectedRevision);
  job.removedRuntimeFields = [...new Set([...job.removedRuntimeFields, ...result.next.removedRuntimeFields])];
  job.newHash = result.next.blockHash;
  return result;
}

async function complete(client, file, job, assertLock) {
  if (job.phase === 'REPLACED') return;
  if (job.phase !== 'DELETE_PENDING') {
    await verify(client, job);
    assertLock();
    job.phase = 'BEFORE_DELETE';
    save(file, job);
    const { revision, oldIndex } = await verify(client, job);
    await client.verifyIdentity(job.identityHash);
    assertLock();
    job.phase = 'DELETE_PENDING';
    job.deleteRevision = revision;
    save(file, job);
    assertLock();
    await client.call(job.documentId, 'DELETE', `/blocks/${job.parentId}/children/batch_delete`,
      { document_revision_id: revision, client_token: job.deleteClientToken },
      { start_index: oldIndex, end_index: oldIndex + 1 });
  }
  await verify(client, job, true);
  assertLock();
  job.phase = 'REPLACED';
  save(file, job);
}

function parseArgs(argv) {
  const args = Object.create(null);
  const flags = ['inspect', 'apply', 'resume', 'accept-new-block-id', 'allow-unreviewed-texts'];
  const values = ['doc', 'block', 'as', 'patches', 'text-patches', 'receipt'];
  for (let i = 0; i < argv.length; i++) {
    const key = argv[i].slice(2);
    check(argv[i].startsWith('--') && !Object.hasOwn(args, key) && (flags.includes(key) || values.includes(key)),
      '未知或重复参数');
    if (flags.includes(key)) args[key] = true;
    else {
      const value = argv[++i];
      check(nonempty(value) && !value.startsWith('--'), '参数缺少值');
      args[key] = value;
    }
  }
  check(['inspect', 'apply', 'resume'].filter(key => args[key]).length === 1 && ['user', 'bot'].includes(args.as),
    '必须指定单一模式和 --as user|bot');
  if (args.resume) {
    check(args.receipt && Object.keys(args).length === 3, '恢复只接受 --receipt 和 --as');
    return args;
  }
  args.doc = parseDocId(args.doc);
  if (args.block !== undefined) check(validId(args.block), '无效的 --block');
  if (args.inspect) {
    check(Object.keys(args).every(key => ['inspect', 'doc', 'block', 'as'].includes(key)), '检查模式不接受写入参数');
    return args;
  }
  check(args.block && args.patches && args['accept-new-block-id'], '需提供 --block、--patches 并明确 --accept-new-block-id');
  for (const key of ['patches', 'text-patches']) {
    const text = args[key];
    if (text) {
      args[key] = parseJson(text.startsWith('@') ? fs.readFileSync(text.slice(1), 'utf8') : text);
      assertSafe(args[key]);
    }
  }
  args.receipt ??= `chart-replacement-${hash([args.doc, args.block]).slice(0, 20)}.json`;
  return args;
}

export async function runReplacement(argv, { runLark: run = runLark } = {}) {
  let job;
  let receipt;
  let phase = 'INPUT';
  try {
    const args = parseArgs(argv);
    assertSafe([args.doc ?? null, args.block ?? null, args.receipt ? path.resolve(args.receipt) : null]);
    phase = 'IDENTITY';
    const client = await connect(args.as, run);
    if (args.inspect) {
      phase = 'INSPECT';
      return await inspect(client, args.doc, args.block);
    }
    check(client.principalVerified, '无法确认当前操作主体身份，禁止执行写入或恢复删除');
    phase = 'RECEIPT';
    receipt = path.resolve(args.receipt);
    return await locked(receipt, async assertLock => {
      if (args.resume) job = restore(receipt, client);
      else {
        check(!fs.lstatSync(receipt, { throwIfNoEntry: false }), '回执已存在，请用 --resume 核对');
        phase = 'PREPARE';
        const result = await prepare(client, args);
        if (!result.job) return result;
        job = result.job;
        await create(client, receipt, job, result.candidate, assertLock);
      }
      await complete(client, receipt, job, assertLock);
      return { status: 'REPLACED', receipt, ...summary(job) };
    });
  } catch (error) {
    const safe = error instanceof CardError || ['INVALID_INPUT','RUNTIME_REQUIRED','UNSUPPORTED_DATA_SHAPE',
      'SOURCE_BOUND','CONFLICT'].includes(error.status);
    return {
      status: safe ? error.status : 'INVALID_INPUT', reason: safe ? error.message : '文件读写或响应解析失败',
      phase, ...(receipt && { receipt }), ...(job && summary(job)),
      ...(Number.isSafeInteger(error.platformCode) && { platformCode: error.platformCode }),
      ...(error.timeout && { timeout: true })
    };
  }
}

if (sameEntry(process.argv[1], import.meta.url)) {
  // 正常中断时停止发起后续请求，等待在途请求退出，让 finally 释放回执锁。
  let interrupted = false;
  const stop = () => { interrupted = true; };
  process.on('SIGINT', stop);
  process.on('SIGTERM', stop);
  const result = await runReplacement(process.argv.slice(2), {
    runLark: async (argv, input) => {
      if (interrupted) throw new Error('interrupted');
      const response = await runLark(argv, input);
      if (interrupted) throw new Error('interrupted');
      return response;
    }
  });
  process.off('SIGINT', stop);
  process.off('SIGTERM', stop);
  if (interrupted) result.reason = '操作中断，已有回执请用 --resume 核对';
  console.log(JSON.stringify(result));
  process.exitCode = ['INSPECTED', 'REPLACED'].includes(result.status) ? 0 : result.status === 'NEEDS_TEXT_REVIEW' ? 2 : 1;
}

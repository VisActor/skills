/* Load only fonts used in the artwork; commit faces only after successful decoding. */
window.__NOTE_FONTS_READY__ = (async () => {
  const config = JSON.parse(document.getElementById('note-font-config').textContent);
  const records = [], runs = new Map();
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(new DOMException('Font loading timed out','TimeoutError')), config.timeout * 1000);
  const finish = () => {
    clearTimeout(timer);
    window.__NOTE_FONTS__ = records;
    let meta = document.querySelector('meta[name="note-font-status"]');
    if (!meta) { meta = document.createElement('meta'); meta.name = 'note-font-status'; document.head.append(meta); }
    meta.content = JSON.stringify(records);
    return records;
  };
  const bounded = task => Promise.race([task, new Promise((_, reject) => {
    if (controller.signal.aborted) reject(Error('Font loading timed out'));
    else controller.signal.addEventListener('abort', () => reject(Error('Font loading timed out')), {once:true});
  })]);
  const request = async (url, expected) => {
    if(!/^[a-f0-9]{64}$/.test(expected || '') || !config.lockedFaces.some(f=>f.url===url && f.sha256===expected)) throw Error('Unpinned font resource');
    const response = await fetch(url, {signal:controller.signal, credentials:'omit'});
    if (!response.ok) throw Error(`Font HTTP ${response.status}`);
    if(response.url !== url) throw Error('Unpinned font redirect');
    const bytes=await response.arrayBuffer();
    if(bytes.byteLength>32*1024*1024) throw Error('Font file exceeds 32 MB');
    const digest=[...new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))].map(n=>n.toString(16).padStart(2,'0')).join('');
    if(digest!==expected) throw Error('Font SHA256 mismatch; refuse resource');
    return bytes;
  };
  const covers = (range, text) => !range || range.split(',').some(part => {
    const ends = part.trim().replace(/^U\+/i,'').split('-');
    const low = parseInt(ends[0].replace(/\?/g,'0'),16);
    const high = parseInt((ends[1] || ends[0]).replace(/\?/g,'F'),16);
    return [...text].some(c => c.codePointAt(0) >= low && c.codePointAt(0) <= high);
  });
  const bytesURI = buffer => {
    const bytes = new Uint8Array(buffer);
    if (bytes.length > 32 * 1024 * 1024) throw Error('Font file exceeds 32 MB');
    let binary = '';
    for (let i=0;i<bytes.length;i+=16384) binary += String.fromCharCode(...bytes.subarray(i,i+16384));
    return 'data:application/octet-stream;base64,' + btoa(binary);
  };
  const parse = css => {
    const sheet = new CSSStyleSheet(); sheet.replaceSync(css);
    return [...sheet.cssRules].filter(r=>r.type===CSSRule.FONT_FACE_RULE).map(r=>({
      family:r.style.getPropertyValue('font-family').replace(/["']/g,'').trim(),
      weight:r.style.getPropertyValue('font-weight').trim() || '400',
      style:r.style.getPropertyValue('font-style').trim() || 'normal',
      unicodeRange:r.style.getPropertyValue('unicode-range').trim(),
      src:r.style.getPropertyValue('src')
    }));
  };
  const weightMatches = (face, weight) => {
    const values = face.weight.split(/\s+/).map(Number);
    return Number(weight) >= Math.min(...values) && Number(weight) <= Math.max(...values);
  };
  const select = (faces, needed) => faces.filter(f=>needed.some(r=>
    f.family===r.family && f.style===r.style && weightMatches(f,r.weight) && covers(f.unicodeRange,r.text)));
  const load = async (faces, needed, source) => {
    if (!faces.length || needed.some(r=>!faces.some(f=>f.family===r.family && f.style===r.style && weightMatches(f,r.weight)))) throw Error('Required font face unavailable');
    const decoding = Promise.all(faces.map(async f => {
      const face = new FontFace(f.family, f.src, {weight:f.weight,style:f.style,...(f.unicodeRange ? {unicodeRange:f.unicodeRange} : {})});
      await face.load(); return {face, spec:f};
    }));
    let localTimer;
    const prepared = await (source==='local-woff2' ? Promise.race([decoding, new Promise((_,reject)=>{
      localTimer=setTimeout(()=>reject(Error('Local font decode timed out')),config.timeout*1000);
    })]).finally(()=>clearTimeout(localTimer)) : bounded(decoding));
    if (source!=='local-woff2' && controller.signal.aborted) throw Error('Font loading timed out');
    // No unloaded remote font enters the document, including after timeout.
    const css = prepared.map(({face,spec:f})=>{
      document.fonts.add(face);
      return `@font-face{font-family:${JSON.stringify(f.family)};font-weight:${f.weight};font-style:${f.style};src:${f.src};${f.unicodeRange ? `unicode-range:${f.unicodeRange};` : ''}}`;
    }).join('\n');
    const style=document.createElement('style');style.dataset.noteFonts=source;style.textContent=css;document.head.append(style);
  };
  try {
    const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
    while(walker.nextNode()) {
      const node=walker.currentNode, el=node.parentElement;
      if(!el?.closest('.page,[data-page]') || el.closest('script,style') || !node.textContent.trim()) continue;
      const css=getComputedStyle(el), family=css.fontFamily.split(',')[0].trim().replace(/["']/g,'');
      if(!config.families.includes(family)) continue;
      const key=family+'|'+css.fontWeight+'|'+css.fontStyle;
      if(!runs.has(key)) runs.set(key,{family,weight:css.fontWeight,style:css.fontStyle,text:''});
      runs.get(key).text+=node.textContent;
    }
    for(const family of new Set([...runs.values()].map(r=>r.family))) {
      const needed=[...runs.values()].filter(r=>r.family===family);
      needed.forEach(r=>r.text=[...new Set(r.text)].join(''));
      const base={family,weights:[...new Set(needed.map(r=>r.weight))],glyphCount:new Set(needed.map(r=>r.text).join('')).size};
      const failures=[];
      let source;
      // Frozen deliveries already contain licensed, embedded faces.
      if([...document.fonts].some(f=>f.family.replace(/["']/g,'')===family)) {
        try {await bounded(Promise.all(needed.map(async r=>{
          const faces=await document.fonts.load(`${r.style} ${r.weight} 24px "${family}"`,r.text);
          if(!faces.length || faces.some(f=>f.status!=='loaded')) throw Error('Existing font unavailable');
        })));source='existing-html';}
        catch(e){failures.push(String(e));}
      }
      if(!source && config.mode==='auto') {
        try {
          const faces=select(config.lockedFaces.map(f=>({...f,src:`url("${f.url}")`})),needed);
          const cache=new Map();
          for(const f of faces) {
            const ref=/url\(\s*["']?([^\s)"']+)/.exec(f.src)?.[1];
            const remote=new URL(ref);
            if(!ref || remote.protocol!=='https:') throw Error('Invalid font URL');
            if(!cache.has(remote.href)) cache.set(remote.href,bytesURI(await request(remote.href,f.sha256)));
            f.src=`url("${cache.get(remote.href)}")`;
          }
          await load(faces,needed,'cdn'); source='cdn';
        } catch(e) {failures.push('cdn: '+String(e));}
      }
      if(!source && config.mode!=='system') {
        try {await load(select(config.local,needed),needed,'local-woff2');source='local-woff2';}
        catch(e){failures.push('local: '+String(e));}
      }
      records.push({...base,status:source?'loaded':'fallback',source:source || 'system',...(failures.length?{reason:failures.join('; ')}:{})});
    }
  } catch(e) {records.push({status:'fallback',source:'system',reason:String(e)});}
  return finish();
})();

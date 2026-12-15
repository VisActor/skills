// Uses an existing managed Page. Reports the real font painting representative glyphs.
export async function inspectVideoFonts(page){
 await page.waitForFunction(()=>window.ready);
 const probes=await page.evaluate(()=>{
  const p=window.TRAVEL_MOVIE||window.OUTFIT_MOVIE||window.FOOD_MOVIE||JSON.parse(document.getElementById('movie-data').textContent),out=[];
  document.querySelectorAll('[data-video-font-probe]').forEach(x=>x.remove());
  const sample=[...new Set([...p.fontConfig.sample].filter(x=>/[\p{L}\p{N}]/u.test(x)))].join('');
  for(const [role,r]of Object.entries(p.fontConfig.roles)){
   const el=document.createElement('span');el.dataset.videoFontProbe=role;el.style.cssText='position:absolute;left:0;top:0;opacity:.01;pointer-events:none;font-size:24px';el.style.fontFamily=VideoFonts.family(role);el.style.fontWeight=r.weight;el.style.fontStyle=r.style;el.textContent=sample;document.body.append(el);out.push({role,requested:r.family,alias:r.alias,weight:r.weight});
  }return out;
 });
 await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve))));
 await page.cdp('DOM.enable');await page.cdp('CSS.enable');const {root}=await page.cdp('DOM.getDocument');
 const results=[];
 for(const p of probes){const {nodeId}=await page.cdp('DOM.querySelector',{nodeId:root.nodeId,selector:'[data-video-font-probe="'+p.role+'"]'});const actual=await page.cdp('CSS.getPlatformFontsForNode',{nodeId});if(!actual.fonts?.length)throw Error('No painted glyph report for '+p.role+'; do not treat this as font verification');results.push({...p,actual:actual.fonts});}
 const mode=await page.evaluate(()=>{const p=window.TRAVEL_MOVIE||window.OUTFIT_MOVIE||window.FOOD_MOVIE||JSON.parse(document.getElementById('movie-data').textContent);return p.fontConfig.mode});
 if(mode==='files'&&results.some(r=>r.actual.some(f=>!f.isCustomFont&&f.glyphCount>0)))throw Error('Configured fonts are missing letters or Chinese glyphs; repair environment resources before export');
 const configuredRoles=await page.evaluate(()=>{const p=window.TRAVEL_MOVIE||window.OUTFIT_MOVIE||window.FOOD_MOVIE||JSON.parse(document.getElementById('movie-data').textContent);return p.fontConfig.roles});
 if(mode==='system'){const norm=x=>String(x).toLowerCase().replace(/[\s_-]/g,'');for(const r of results){const f=configuredRoles[r.role],allowed=[f.family,f.local,...(f.allowedFamilies||[])].filter(Boolean).map(norm);if(r.actual.some(a=>a.glyphCount>0&&!allowed.includes(norm(a.familyName))))throw Error('System font glyph fallback for '+r.role+'; choose a covering environment font or declare its localized allowedFamilies')}}
 await page.evaluate(results=>{window.videoFontInspection={ready:true,roles:results};document.querySelectorAll('[data-video-font-probe]').forEach(x=>x.remove())},results);
 return results;
}

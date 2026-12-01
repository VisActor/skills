/* A full-body subject leads; smaller cutouts follow in numbered detail panels. */
(function(root){
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[c]));
function buildSvg(c,images){
 const p=c.palette==='custom'?c.colors:OutfitCollection.palettes[c.palette];
 const text=(x,y,s,z,fill=p.ink,extra='')=>`<text x="${x}" y="${y}" font-size="${z}" fill="${fill}" ${extra}>${esc(s)}</text>`;
 const latin=(x,y,s,z,fill=p.ink,extra='')=>text(x,y,s,z,fill,`data-font-role="latin" font-weight="700" ${extra}`);
 const count=c.products.length;
 const measure=(item,sw)=>{
  const hasImage=Boolean(images[item.id]);
  const rows=[{role:'title',size:hasImage?26:34,value:item.name},{role:'body',size:hasImage?20:26,value:item.note},{role:'meta',size:17,value:item.reason}].filter(r=>r.value);
  rows.forEach(r=>r.lines=root.ComicContent.wrap(r.value,sw-26,r.size));
  const ch=rows.reduce((n,r)=>n+r.lines.length*(r.size+6)+20,0)-Math.max(0,rows.length-1)*8;
  return {hasImage,rows,ch};
 };
 const d=root.ComicPanels.generate({count,width:478,height:840,seed:c.seed>>>0,gutter:18,rootAxis:count===4?'V':'H',rootFirstCount:count>1?Math.ceil(count/2):null,minSlant:.08,maxSlant:.19,minSize:[140,155],allowSmallRegion:true,
  acceptCell:(box,i)=>{const {hasImage,ch}=measure(c.products[i],box[2]);return hasImage?box[3]-ch-64>=95:ch<=box[3]-57;}});
 let out=`<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1440" viewBox="0 0 1080 1440" data-outfit-style="subject-led"><defs><pattern id="dots" width="11" height="11" patternUnits="userSpaceOnUse"><circle cx="2" cy="2" r="1" fill="${p.ink}" opacity=".10"/></pattern></defs><rect width="1080" height="1440" fill="${p.paper}"/><rect x="24" y="24" width="1032" height="1392" fill="none" stroke="${p.ink}" stroke-width="3"/><g font-family="PingFang SC,Microsoft YaHei,sans-serif">`;
 out+=latin(49,66,'THE OUTFIT FILE / '+String(c.lookNumber).padStart(2,'0'),22)+text(1028,66,'穿搭拆解',21,p.ink,'text-anchor="end"');
 out+=text(48,196,c.title,Math.min(132,960/c.title.length),p.ink,'data-font-role="display"');
 out+=`<path d="M50 220H276" stroke="${p.outer}" stroke-width="9"/>`+text(50,261,c.subtitle,27);
 out+=`<g data-panel-mode="procedural" data-panel-seed="${c.seed}" data-panel-signature="hero+${esc(d.signature)}" data-composition="subject-led">`;
 // The photograph can cross the coloured panel edge without losing the complete silhouette.
 out+=`<g data-panel-index="1" data-section-photo="hero"><polygon points="48,330 505,296 533,1118 48,1148" fill="${p.blue}" stroke="${p.ink}" stroke-width="4"/><polygon points="48,330 505,296 533,1118 48,1148" fill="url(#dots)"/>${latin(65,370,'LOOK '+String(c.lookNumber).padStart(2,'0'),35)}<g data-photo="hero"><image href="${esc(images.hero)}" x="38" y="386" width="504" height="720" preserveAspectRatio="xMidYMid meet"/></g></g>`;
 d.cells.forEach((cell,i)=>{
  const item=c.products[i],key=item.id,[sx,sy,sw,sh]=cell.safeBox,x=sx+560,y=sy+298;
  const {hasImage,rows,ch}=measure(item,sw),ih=sh-ch-64;
  const points=cell.points.map(([a,b])=>[a+560,b+298]),pts=points.map(p=>p.join(',')).join(' ');
  out+=`<g data-panel-index="${i+2}" data-section-photo="${key}"><polygon points="${pts}" fill="${i%2?p.paper:p.yellow}" stroke="${p.ink}" stroke-width="4"/>`;
  out+=latin(x+5,y+27,String(item.number||i+1).padStart(2,'0'),25,p.outer);
  if(hasImage)out+=`<g data-photo="${key}"><image href="${esc(images[key])}" x="${x+6}" y="${y+40}" width="${sw-12}" height="${ih}" preserveAspectRatio="xMidYMid meet"/></g>`;
  let ty=hasImage?y+40+ih+12:y+45+Math.max(0,(sh-ch-57)/2);
  rows.forEach(r=>{const h=r.lines.length*(r.size+6)+20;out+=`<g data-copy-role="${r.role}" data-textbox="${x},${ty},${sw},${h}">`;r.lines.forEach((s,j)=>out+=text(x+13,ty+11+r.size+j*(r.size+6),s,r.size,p.ink,`data-font-role="${r.role==='title'?'display':'annotation'}" font-weight="${r.role==='title'?400:300}"`));out+='</g>';ty+=h-8;});
  out+='</g>';
 });
 out+='</g>';
 // A short seam line connects the cutout composition, never implying an unverified same-item match.
 out+=`<path d="M510 782H553M538 772L553 782L538 792" fill="none" stroke="${p.outer}" stroke-width="3"/>`;
 const heroNote=[c.heroCaption,c.colorLine,c.sceneLine].filter(Boolean).join(' · ');
 out+=text(56,1308,heroNote,Math.min(22,968/Math.max(1,heroNote.length)),p.ink,'data-font-role="annotation" font-weight="300"');
 out+=`<path d="M52 1331H1028" stroke="${p.ink}" stroke-width="2"/>`+latin(54,1373,'MIX / MATCH',20,p.outer);
 out+=text(259,1373,c.formula,Math.min(31,756/c.formula.length));
 out+=text(1028,1402,'LOOK '+String(c.lookNumber).padStart(2,'0'),16,p.ink,'text-anchor="end"');
 return out+'</g></svg>';
}
function buildPages(c,images){
 if(c.products.length<=4){
  try{return [buildSvg(c,images)];}catch(e){
   if(!/无法容纳|文案空间|文字过多/.test(String(e)))throw e;
  }
 }
 // Keep the same subject-led template and paginate real items instead of shrinking text.
 const chunks=[];
 for(let i=0;i<c.products.length;i+=2)chunks.push(c.products.slice(i,i+2));
 return chunks.map((products,i)=>buildSvg({...c,products,seed:(c.seed+i)>>>0},images));
}
root.OutfitProcedural={buildSvg,buildPages};
})(typeof window==='undefined'?globalThis:window);

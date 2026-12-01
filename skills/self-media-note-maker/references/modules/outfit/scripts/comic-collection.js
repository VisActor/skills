(function(scope){
const defaults={title:'',subtitle:'',formula:'',heroCaption:'',colorLine:'',sceneLine:'',footer:'',caption:'',palette:'pop',seed:1,lookNumber:1,products:[],looks:[]};
const palettes={pop:{paper:'#fff7e6',ink:'#19191c',outer:'#e94f40',blue:'#83b9df',yellow:'#f7d34c',green:'#b4cd9c',pink:'#eea8a2'},retro:{paper:'#fff2d9',ink:'#262322',outer:'#b94d3e',blue:'#8fb7c1',yellow:'#e7be64',green:'#a7bba3',pink:'#d8a394'},candy:{paper:'#fff6e6',ink:'#252037',outer:'#7160ac',blue:'#afc9f0',yellow:'#f9d969',green:'#b9d9be',pink:'#eeadc5'}};
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[c]));
function buildSvg(input={},images={}){
const c={...defaults,...input},p=c.palette==='custom'?c.colors:(palettes[c.palette]||palettes.pop),jitter=((c.seed%7)-3)*.35;
const txt=(x,y,s,z=30,fill=p.ink,extra='')=>`<text x="${x}" y="${y}" font-family="PingFang SC,Heiti SC,Microsoft YaHei,sans-serif" font-weight="800" font-size="${z}" fill="${fill}" ${extra}>${esc(s)}</text>`;
const eng=(x,y,s,z=30,fill=p.ink,extra='')=>txt(x,y,s,z,fill,`data-font-role="latin" style="font-family:Arial Black,Arial,sans-serif;font-weight:900;font-style:italic" ${extra}`);
const poly=(pts,fill,w=5)=>`<polygon points="${pts}" fill="${fill}" stroke="${p.ink}" stroke-width="${w}"/>`;
const star=(cx,cy,rx,ry)=>poly(Array.from({length:22},(_,i)=>{const a=i*Math.PI/11,r=i%2?.73:1;return `${cx+Math.cos(a)*rx*r},${cy+Math.sin(a)*ry*r}`}).join(' '),p.yellow,5);
const n=c.looks.length;
const cards=n===1?[{x:264,y:390,w:552,h:780,a:-jitter,color:p.blue}]:n===3?[{x:64,y:428,w:290,h:737,a:-4-jitter,color:p.blue},{x:392,y:359,w:296,h:812,a:jitter/2,color:p.pink},{x:726,y:427,w:290,h:737,a:4+jitter,color:p.green}]:Array.from({length:n},(_,i)=>({x:n===2?106+i*465:53+i*247,y:390+(i%2)*34,w:n===2?405:224,h:780-(i%2)*34,a:(i%2?1:-1)*(1.5+jitter/2),color:[p.blue,p.pink,p.green,p.yellow][i]}));
const card=(o,i)=>{const l=c.looks[i],h=o.h;return `<g transform="rotate(${o.a} ${o.x+o.w/2} ${o.y+h/2})"><rect x="${o.x+9}" y="${o.y+10}" width="${o.w}" height="${h}" fill="${p.ink}"/><rect x="${o.x}" y="${o.y}" width="${o.w}" height="${h}" fill="${p.paper}" stroke="${p.ink}" stroke-width="5"/><rect x="${o.x+12}" y="${o.y+57}" width="${o.w-24}" height="${h-160}" fill="${o.color}"/><rect x="${o.x+12}" y="${o.y+57}" width="${o.w-24}" height="${h-160}" fill="url(#dots)"/>
${eng(o.x+15,o.y+38,'LOOK '+String(l.number).padStart(2,'0'),n===4?18:23)}${eng(o.x+o.w-15,o.y+38,l.tag,n===4?11:15,p.ink,'text-anchor="end"')}
<image href="${esc(images[l.id]||'')}" x="${o.x+20}" y="${o.y+69}" width="${o.w-40}" height="${h-183}" preserveAspectRatio="xMidYMid meet"/>
${txt(o.x+o.w/2,o.y+h-60,l.name,Math.min(36,(o.w-24)/Math.max(1,l.name.length)),p.ink,'text-anchor="middle"')}${txt(o.x+o.w/2,o.y+h-22,l.note,Math.min(24,(o.w-24)/Math.max(1,l.note.length)),p.ink,'text-anchor="middle"')}
<rect x="${o.x+o.w/2-54}" y="${o.y-12}" width="108" height="27" fill="${p.paper}" opacity=".85" transform="rotate(-4 ${o.x+o.w/2} ${o.y})"/></g>`;};
return `<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1440" viewBox="0 0 1080 1440" role="img" aria-label="多套穿搭漫画集锦封面"><title>穿搭集锦 · 组图封面</title><defs><pattern id="dots" width="12" height="12" patternUnits="userSpaceOnUse"><circle cx="3" cy="3" r="${1.25+c.seed%3*.15}" fill="${p.ink}" opacity=".16"/></pattern><clipPath id="page"><rect x="27" y="27" width="1026" height="1386"/></clipPath><filter id="sticker" x="-15%" y="-10%" width="130%" height="120%"><feMorphology in="SourceAlpha" operator="dilate" radius="3" result="edge"/><feFlood flood-color="${p.paper}"/><feComposite in2="edge" operator="in" result="white"/><feOffset in="edge" dx="3" dy="4" result="offset"/><feFlood flood-color="${p.ink}"/><feComposite in2="offset" operator="in"/><feMerge><feMergeNode/><feMergeNode in="white"/><feMergeNode in="SourceGraphic"/></feMerge></filter></defs>
<rect width="1080" height="1440" fill="${p.paper}"/><g clip-path="url(#page)"><rect x="27" y="27" width="1026" height="1386" fill="${p.yellow}"/>
${poly('27,286 1053,312 1053,1198 27,1231',p.blue,7)}${poly('27,570 1053,339 1053,770 27,1061',p.pink,7)}
<rect x="27" y="290" width="1026" height="944" fill="url(#dots)"/>
${Array.from({length:18},(_,i)=>{const a=i*Math.PI/9,dx=Math.cos(a),dy=Math.sin(a),end=Math.min(Math.abs(dx)>1e-6?((dx>0?1053:27)-540)/dx:Infinity,Math.abs(dy)>1e-6?((dy>0?1413:27)-760)/dy:Infinity);return `<path d="M${540+dx*280} ${760+dy*280}L${540+dx*end} ${760+dy*end}" stroke="${p.ink}" opacity=".14" stroke-width="2"/>`}).join('')}
${poly('27,27 1053,27 1053,304 27,284',p.paper,7)}
${eng(51,70,'THE OUTFIT COLLECTION',25)}${txt(1026,70,'穿搭集锦 / VOL.01',22,p.ink,'text-anchor="end"')}
${txt(59,187,c.title,Math.min(112,925/Math.max(1,c.title.length)),p.outer,`data-font-role="display" stroke="${p.ink}" stroke-width="8" paint-order="stroke"`)}${txt(51,178,c.title,Math.min(112,925/Math.max(1,c.title.length)),p.paper,`data-font-role="display" stroke="${p.ink}" stroke-width="5" paint-order="stroke"`)}
${txt(53,240,c.subtitle,31)}
${poly('64,320 312,320 301,377 54,377',p.ink,3)}${eng(183,359,n+(n===1?' LOOK':' LOOKS'),35,p.paper,'text-anchor="middle"')}
${star(899,344,111,65)}${eng(899,354,'OOTD!',37,p.ink,'text-anchor="middle"')}
${cards.map(card).join('')}
${poly('46,1235 1034,1214 1034,1368 46,1368',p.paper,5)}
${c.looks.map((l,i)=>`${eng(72+i*(938/n),1267,String(l.number).padStart(2,'0'),26,p.outer)}${txt(118+i*(938/n),1267,l.name,Math.min(25,(938/n-68)/Math.max(1,l.name.length)))}`).join('')}
${txt(540,1332,c.footer,35,p.ink,'text-anchor="middle"')}
${txt(540,1400,c.caption,20,p.ink,'text-anchor="middle"')}
</g><rect x="24" y="24" width="1032" height="1392" fill="none" stroke="${p.ink}" stroke-width="7"/></svg>`;
}
const api={defaults,palettes,buildSvg};if(typeof module!=='undefined')module.exports=api;else scope.OutfitCollection=api;
})(typeof window!=='undefined'?window:globalThis);

/* Authored copy with template-specific lettering. Never generates or rewrites words. */
window.OutfitCaptions=(()=>{
 const clamp=v=>Math.max(0,Math.min(1,v)),CLOSING=new Set([...'，。！？、；：）》」』】,.!?;:)']),BREAKS=new Set([...'，、；：！？,.!?;:']);
 function splitBalanced(items,chOf,widthOf,width){
  const total=widthOf(items);if(total<=width||!items.length)return[items];
  let best=null,bestScore=1e9;
  for(let k=1;k<items.length;k++){
   const left=items.slice(0,k),right=items.slice(k),w1=widthOf(left),w2=widthOf(right);
   if(w1>width||w2>width)continue;
   const tail=right.length,head=left.length,startsBad=CLOSING.has(chOf(right[0])),afterBreak=BREAKS.has(chOf(left[left.length-1]));
   let score=Math.abs(w1-w2);
   if(startsBad)score+=5000;
   if(tail<4)score+=(4-tail)*1200;
   if(head<4)score+=(4-head)*900;
   if(afterBreak&&tail>=4&&head>=4)score-=420;
   if(score<bestScore){bestScore=score;best=[left,right]}
  }
  if(best)return best;
  const out=[];let row=[],w=0;
  for(const it of items){const m=widthOf([it]);if(row.length&&w+m>width){out.push(row);row=[];w=0}row.push(it);w+=m}
  if(row.length)out.push(row);return out;
 }
 function lines(c,text,width){
  const out=[];
  for(const raw of text.split('\n')){
   const rows=splitBalanced([...raw],ch=>ch,arr=>c.measureText(arr.join('')).width,width);
   for(const r of rows)out.push(r.join(''));
  }
  return out;
 }
 function torn(c,x,y,w,h,fill){c.fillStyle=fill;c.beginPath();c.moveTo(x,y);for(let i=0;i<=32;i++)c.lineTo(x+w*i/32,y+(i*7%5));for(let i=32;i>=0;i--)c.lineTo(x+w*i/32,y+h-(i*11%5));c.closePath();c.fill()}
 function marker(c,x,y,w,color){c.fillStyle=color;c.beginPath();c.moveTo(x-5,y+6);c.lineTo(x+w+5,y);c.lineTo(x+w+2,y+22);c.lineTo(x-3,y+25);c.closePath();c.fill()}
 function editorial({P,c,shot,local,cap,errors}){
  const p=P.visual.palette,size=P.videoText?.size??64,y=shot.captionY??P.videoText?.y??1500,width=888,lh=size*1.28;
  const emphasis=cap.emphasis||[],spans=[];for(const word of emphasis){let at=cap.text.indexOf(word);while(at>=0){spans.push([at,at+word.length]);at=cap.text.indexOf(word,at+word.length)}}
  let at=0;const glyphs=[...cap.text].map(ch=>{const emphasized=spans.some(([a,b])=>at>=a&&at<b);at+=ch.length;return{ch,role:emphasized?'heading':'body',emphasized}});
  const measure=g=>{c.font=VideoFonts.font(size,g.role);return c.measureText(g.ch).width};
  let rows=[],offset=0;
  if(cap.lines){for(const text of cap.lines){const n=[...text].length;rows.push(glyphs.slice(offset,offset+n));offset+=n}}
  else{
   let seg=[];
   const flush=()=>{if(seg.length)rows.push(...splitBalanced(seg,g=>g.ch,arr=>arr.reduce((w,g)=>w+measure(g),0),width));seg=[]};
   for(const g of glyphs){if(g.ch==='\n')flush();else seg.push(g)}
   flush();
  }
  const widest=Math.max(...rows.map(row=>row.reduce((w,g)=>w+measure(g),0))),h=rows.length*lh+25;
  if(rows.length>2||widest>width||y+h+16>1740){errors.push('Editorial caption exceeds reading area; author fitting lines or split the shot');return}
  const entry=clamp((local-cap.start)/.2),exit=clamp((cap.end-local)/.12),scale=1+.045*Math.sin(entry*Math.PI)*(1-entry);
  c.save();c.translate(540,y+10*(1-entry)*(1-entry));c.scale(scale,scale);c.globalAlpha=Math.min(clamp((local-cap.start)/.1),exit);c.textAlign='left';c.textBaseline='top';c.lineJoin='round';
  const chunks=[];
  rows.forEach((row,i)=>{
   let x=-row.reduce((w,g)=>w+measure(g),0)/2;const yy=i*lh;
   const runs=[];
   for(let j=0;j<row.length;){let end=j+1;while(end<row.length&&row[end].role===row[j].role)end++;
    const part=row.slice(j,end),text=part.map(g=>g.ch).join(''),role=part[0].role;c.font=VideoFonts.font(size,role);const w=c.measureText(text).width;
    runs.push({text,role,x,w});x+=w;j=end;
   }
   // All paper is painted before any glyph, so one label never hides its neighbour.
   for(const {role,x,w}of runs)if(role==='heading'){
    c.save();c.translate(x-9,yy-4);c.rotate(-.018);c.fillStyle=p.accent;c.beginPath();c.roundRect(0,0,w+18,size+15,8);c.fill();c.restore();
   }
   for(const {text,role,x,w}of runs){
    c.font=VideoFonts.font(size,role);
    if(role==='heading'){
     c.strokeStyle=p.paper;c.lineWidth=4;c.strokeText(text,x,yy);c.fillStyle=p.accentInk;c.fillText(text,x,yy);
    }else{
     c.shadowColor=VideoAppearance.alpha(p.ink,.9);c.shadowBlur=0;c.shadowOffsetX=3;c.shadowOffsetY=4;c.strokeStyle=p.ink;c.lineWidth=5;c.strokeText(text,x,yy);c.shadowColor='transparent';c.fillStyle=p.paper;c.fillText(text,x,yy);
    }
    chunks.push({text,role,x:x+540,y:y+yy,width:w});
   }
  });c.restore();window.captionState={text:cap.text,sourceRefs:cap.sourceRefs,lines:rows.map(row=>row.map(g=>g.ch).join('')),treatment:'camera-editorial',emphasis,chunks,bounds:[540-widest/2-18,y-16,widest+36,h+32],entry};
 }
 function paint({P,c,shot,local,errors=[],variant='paper'}){
  let caps=shot.captions||[];
  if(!P.videoText&&caps.length===0&&shot.title)caps=[{text:shot.title,start:.2,end:shot.duration,sourceRefs:[]}];
  const cap=caps.find(s=>local>=s.start&&local<s.end);window.captionState=null;if(!cap)return;
  const kind=P.videoText?.treatment&&P.videoText.treatment!=='auto'?P.videoText.treatment:({'item-selector':'desktop-sticker','fashion-collage':'cut-paper','street-camera':'camera-pop','snapshot-paper':'outline-pop'}[P.style]||'outline-pop');
  if(kind==='camera-editorial'){editorial({P,c,shot,local,cap,errors});return}
  const p=P.visual.palette,size=kind==='plain'?48:56,width=864,y=shot.captionY??P.videoText?.y??1460,lh=kind==='plain'?63:76,pad=26;
  c.save();c.font=VideoFonts.font(size,kind==='plain'?'body':'heading');c.textBaseline='top';c.textAlign='left';c.lineJoin='round';
  const ls=lines(c,cap.lines?cap.lines.join('\n'):cap.text,width),widest=Math.max(...ls.map(s=>c.measureText(s).width)),h=ls.length*lh+36;
  if(ls.length>2||y<0||y+h+20>1740){errors.push('Caption exceeds reading area; reflow the authored sentence or split its timing');c.restore();return}
  const elapsed=local-cap.start,entry=clamp(elapsed/.18),exit=clamp((cap.end-local)/.10),settle=1+.07*Math.sin(entry*Math.PI)*(1-entry),dy=12*(1-entry)*(1-entry);
  c.globalAlpha=Math.min(clamp(elapsed/.10),exit);c.translate(540,y+dy);c.scale(settle,settle);
  const spans=[];for(const key of cap.emphasis||[]){let at=cap.text.indexOf(key);while(at>=0){spans.push([at,at+key.length]);at=cap.text.indexOf(key,at+key.length)}}
  let offset=0;const highlighted=[];
  ls.forEach((text,i)=>{
   const w=c.measureText(text).width,x=-w/2,yy=i*lh,angle=kind==='cut-paper'?(i%2?.012:-.015):0;c.save();c.rotate(angle);
   if(kind==='plain'){c.fillStyle=variant==='camera'?'#101719ed':p.paper;c.fillRect(-width/2-pad,yy-15,width+pad*2,lh+22)}
   if(kind==='desktop-sticker'){
    c.shadowColor=VideoAppearance.alpha(p.shadow,.22);c.shadowBlur=12;c.shadowOffsetY=5;c.fillStyle=p.paper;c.beginPath();c.roundRect(x-20,yy-8,w+40,67,8);c.fill();c.shadowColor='transparent';c.strokeStyle=p.line;c.lineWidth=1;c.stroke();
   }
   if(kind==='cut-paper'){
    c.save();c.translate(5,7);torn(c,x-24,yy-12,w+48,78,p.shadow);c.restore();torn(c,x-24,yy-12,w+48,78,i%2?p.paper:p.accent);
   }
   let xx=x;
   for(const ch of text){const cw=c.measureText(ch).width,em=spans.some(([a,b])=>offset>=a&&offset<b);
    if(em&&(kind==='desktop-sticker'||kind==='outline-pop'))marker(c,xx,yy+42,cw,p.accent);
    if(kind==='camera-pop'||kind==='outline-pop'){
     c.shadowColor=VideoAppearance.alpha(p.shadow,.6);c.shadowBlur=kind==='camera-pop'?9:6;c.shadowOffsetY=5;c.strokeStyle=kind==='camera-pop'?p.ink:p.paper;c.lineWidth=kind==='camera-pop'?10:13;c.strokeText(ch,xx,yy);c.shadowColor='transparent';
    }
    c.fillStyle=kind==='camera-pop'?(em?p.accent:p.paper):kind==='plain'&&variant==='camera'?'#fff':p.paperInk;c.fillText(ch,xx,yy);
    if(em)highlighted.push(ch);xx+=cw;offset+=ch.length;
   }
   if(cap.text[offset]==='\n')offset++;
   if(kind==='outline-pop'){c.strokeStyle=p.accent;c.lineWidth=4;c.beginPath();c.moveTo(x-17,yy+18);c.lineTo(x-28,yy+8);c.moveTo(x+w+16,yy+24);c.lineTo(x+w+27,yy+14);c.stroke()}
   c.restore();
  });c.restore();
  window.captionState={text:cap.text,sourceRefs:cap.sourceRefs,lines:ls,treatment:kind,emphasis:cap.emphasis||[],highlighted:highlighted.join(''),bounds:[540-widest/2-pad,y-20,widest+pad*2,h+40],entry};
 }
 return{paint};
})();

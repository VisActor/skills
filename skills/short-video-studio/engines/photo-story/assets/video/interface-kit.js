/* Structural video interfaces. All colors remain authored per post; no UI copy is added. */
window.OutfitInterface=(()=>{
 const clamp=x=>Math.max(0,Math.min(1,x));
 function shape(c,x,y,w,h,r,fill,stroke,width=1.5){c.beginPath();c.roundRect(x,y,w,h,r);if(fill){c.fillStyle=fill;c.fill()}if(stroke){c.strokeStyle=stroke;c.lineWidth=width;c.stroke()}}
 function line(c,x,y,x2,y2,color,w=1.5){c.beginPath();c.moveTo(x,y);c.lineTo(x2,y2);c.strokeStyle=color;c.lineWidth=w;c.stroke()}
 function dot(c,x,y,r,color){c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.fillStyle=color;c.fill()}
 function alpha(p,a){return p.slice(0,7)+Math.round(clamp(a)*255).toString(16).padStart(2,'0')}
 function paper(c,x,y,w,h,fill){c.beginPath();c.moveTo(x,y);for(let i=0;i<=32;i++)c.lineTo(x+w*i/32,y+(i*23%9));c.lineTo(x+w,y+h);for(let i=32;i>=0;i--)c.lineTo(x+w*i/32,y+h-(i*11%10));c.closePath();c.fillStyle=fill;c.fill()}
 function windowFrame({c,x,y,w,h,p,active=false,main=false}){
  const bar=main?66:Math.min(38,Math.max(18,w*.075)),r=main?20:Math.min(12,w*.025),top=y-bar;
  c.save();c.shadowColor=alpha(p.shadow,main?.18:.14);c.shadowBlur=main?0:12;c.shadowOffsetX=main?9:3;c.shadowOffsetY=main?11:7;
  shape(c,x-2,top-2,w+4,h+bar+4,r,p.paper,p.ink,main?2.2:1.6);c.restore();
  c.save();c.beginPath();c.roundRect(x,top,w,h+bar,r);c.clip();shape(c,x,top,w,bar,0,active?p.accent:p.secondary);line(c,x,top+bar,x+w,top+bar,alpha(p.ink,.4),1.2);c.restore();
  const rr=main?6:Math.max(2.5,Math.min(4.5,w*.012));
  if(main){for(let i=0;i<3;i++)dot(c,x+25+i*23,top+bar/2,rr,i===0?p.accent:i===1?p.line:p.ink);const xx=x+w-32,yy=top+bar/2;line(c,xx-81,yy+4,xx-66,yy+4,p.ink,2);shape(c,xx-44,yy-6,13,12,1,null,p.ink,1.8);line(c,xx-7,yy-6,xx+5,yy+6,p.ink,1.8);line(c,xx-7,yy+6,xx+5,yy-6,p.ink,1.8)}
  else{dot(c,x+12,top+bar/2,rr,active?p.accentInk:p.muted);line(c,x+w-18,top+bar/2+2,x+w-10,top+bar/2+2,active?p.accentInk:p.muted,1.3)}
  return {bar,top};
 }
 function desktop({c,p,t,duration,shot}){
  const g=c.createLinearGradient(0,0,1080,1920);g.addColorStop(0,p.bg);g.addColorStop(1,p.secondary);c.fillStyle=g;c.fillRect(0,0,1080,1920);
  c.save();c.strokeStyle=alpha(p.ink,.035);c.lineWidth=1;for(let x=-1200;x<1800;x+=90){c.beginPath();c.moveTo(x,0);c.lineTo(x+1200,1920);c.stroke()}c.restore();
  windowFrame({c,x:40,y:150,w:1000,h:1590,p,main:true});
  shape(c,446,1792,188,65,23,alpha(p.paper,.75),alpha(p.ink,.14),1.2);
  const activeIndex={overview:0,detail:2,compare:1,advice:0,confirm:1}[shot?.function]??0;
  for(let i=0;i<3;i++){const x=466+i*53;shape(c,x,1805,37,37,9,i===activeIndex?p.accent:p.secondary);if(i===0){for(let j=0;j<4;j++)shape(c,x+9+(j%2)*11,1814+Math.floor(j/2)*11,7,7,1,p.ink)}else if(i===1){line(c,x+10,1816,x+27,1816,p.ink,2);line(c,x+10,1824,x+23,1824,p.ink,2);line(c,x+10,1832,x+27,1832,p.ink,2)}else{c.save();c.strokeStyle=p.ink;c.lineWidth=2;c.beginPath();c.arc(x+16,1822,7,0,Math.PI*2);c.stroke();line(c,x+22,1828,x+28,1834,p.ink,2);c.restore()}}
 }
 function collageStage({c,p,t,duration}){
  c.save();c.fillStyle=alpha(p.ink,.035);for(let i=0;i<420;i++)c.fillRect(i*137%1080,i*277%1920,1+(i%3),1);c.restore();
  // Physical paper edges and binding holes carry the style; no slogans or page numbers.
  paper(c,-10,1820,1100,105,alpha(p.secondary,.66));
  for(let j=0;j<5;j++)dot(c,35,280+j*288,4.5,alpha(p.ink,.16));
 }
 function cutoutMat({c,w,h,p,angle=0}){
  c.save();c.rotate(-.035-angle*.3);c.shadowColor=alpha(p.shadow,.1);c.shadowBlur=13;c.shadowOffsetY=7;
  paper(c,-w*.37,-h*.28,w*.75,h*.68,alpha(p.secondary,.94));c.shadowColor='transparent';
  c.translate(-w*.24,-h*.29);c.rotate(-.07);shape(c,-30,-10,74,24,0,alpha(p.accent,.55));c.restore();
 }
 function photoFrame({c,w,h,p,desktop:desk=false}){
  if(desk)return windowFrame({c,x:-w/2-8,y:-h/2-2,w:w+16,h:h+85,p});
  c.save();c.shadowColor=alpha(p.shadow,.2);c.shadowBlur=17;c.shadowOffsetY=8;paper(c,-w/2-12,-h/2-14,w+24,h+98,p.paper);c.shadowColor='transparent';
  c.translate(-w*.23,-h/2-15);c.rotate(-.075);shape(c,-35,-10,93,25,0,alpha(p.accent,.55));c.restore();
 }
 function titleAccent({c,x,y,width,p}){c.save();c.translate(x,y);c.rotate(-.012);paper(c,-6,52,Math.min(780,width+24),23,alpha(p.accent,.8));c.restore()}
 function ornaments({c,P,p,t,shot}){
  for(const [i,o]of (P.visual?.ornaments||[]).entries()){
   if(o.functions?.length&&!o.functions.includes(shot.function))continue;
   c.save();c.globalAlpha=o.opacity??.45;
   c.translate(o.x+o.w/2,o.y+o.h/2+(o.motion==='float'?Math.sin(t*1.4+i)*4:0));c.rotate((o.angle??0)+(o.motion==='float'?Math.sin(t*.8+i)*.018:0));
   if(o.type==='grid'){
    c.strokeStyle=p.line;c.lineWidth=.8;for(let x=-o.w/2;x<=o.w/2;x+=26)line(c,x,-o.h/2,x,o.h/2,p.line,.8);for(let y=-o.h/2;y<=o.h/2;y+=26)line(c,-o.w/2,y,o.w/2,y,p.line,.8);c.restore();continue;
   }
   c.scale(o.w/200,o.h/160);c.translate(-100,-80);c.lineCap='round';c.lineJoin='round';c.strokeStyle=p.ink;c.lineWidth=2.6;
   if(o.type==='hanger'){
    c.beginPath();c.moveTo(91,43);c.bezierCurveTo(69,21,105,6,113,25);c.bezierCurveTo(122,45,97,47,99,65);c.lineTo(26,111);c.quadraticCurveTo(18,122,35,123);c.lineTo(168,123);c.quadraticCurveTo(183,121,171,112);c.lineTo(104,71);c.stroke();
   }else if(o.type==='fabric'){
    c.save();c.shadowColor=alpha(p.shadow,.2);c.shadowBlur=8;c.shadowOffsetY=5;paper(c,15,18,174,126,p.secondary);c.shadowColor='transparent';c.beginPath();c.rect(20,22,164,116);c.clip();
    for(let j=0;j<14;j++)line(c,20+j*13,18,20+j*13,144,alpha(p.ink,.25),1);for(let j=0;j<10;j++)line(c,15,20+j*14,190,20+j*14,alpha(p.ink,.16),1);
    c.setLineDash([4,5]);shape(c,29,32,145,99,3,null,alpha(p.ink,.55),1.6);c.restore();
   }else if(o.type==='swatch-fan'){
    for(let j=0;j<3;j++){c.save();c.translate(100,130);c.rotate((j-1)*.27);c.shadowColor=alpha(p.shadow,.13);c.shadowBlur=7;shape(c,-39,-115,78,126,5,[p.secondary,p.accent,p.paper][j],alpha(p.ink,.28),1);c.shadowColor='transparent';for(let k=0;k<6;k++)line(c,-29,-100+k*15,29,-100+k*15,alpha(p.ink,.12),1);dot(c,0,-2,5,p.line);c.restore()}
   }else if(o.type==='ruler'){
    shape(c,5,25,190,103,3,p.secondary,alpha(p.ink,.4),1.3);for(let j=0;j<20;j++)line(c,10+j*9.5,28,10+j*9.5,j%5===0?89:j%2===0?65:54,p.ink,1.5);
   }else if(o.type==='stitch'){
    c.setLineDash([6,6]);c.beginPath();c.moveTo(6,93);c.bezierCurveTo(50,18,130,143,194,62);c.stroke();c.setLineDash([]);dot(c,8,92,3,p.accent);dot(c,191,64,3,p.accent);
   }else if(o.type==='safety-pin'){
    c.beginPath();c.moveTo(52,37);c.bezierCurveTo(0,32,12,110,55,111);c.lineTo(169,111);c.quadraticCurveTo(194,101,177,75);c.lineTo(65,38);c.stroke();c.beginPath();c.moveTo(59,109);c.lineTo(156,66);c.lineTo(178,74);c.stroke();c.beginPath();c.arc(47,75,10,0,Math.PI*2);c.stroke();
   }else if(o.type==='button'){
    dot(c,100,80,56,p.accent);c.beginPath();c.arc(100,80,46,0,Math.PI*2);c.stroke();for(let j=0;j<4;j++)dot(c,85+(j%2)*30,65+Math.floor(j/2)*30,5,p.ink);line(c,85,65,115,95,p.paper,3);line(c,115,65,85,95,p.paper,3);
   }
   c.restore();
  }
 }
 return {windowFrame,desktop,collageStage,cutoutMat,photoFrame,titleAccent,ornaments};
})();

/* One timeline: opening, functional stages, whole-stage transitions, global packaging. */
window.OutfitVideo=(()=>{
 const P=window.OUTFIT_MOVIE,C=document.querySelector('canvas'),c=C.getContext('2d'),W=1080,H=1920,p=P.visual.palette;
 const engines={},photos={},cutouts={},outlines={},glows={},scenes={},decorations={},buffers=[document.createElement('canvas'),document.createElement('canvas')];buffers.forEach(x=>{x.width=W;x.height=H});
 const clamp=x=>Math.max(0,Math.min(1,x)),ease=x=>{x=clamp(x);return x*x*(3-2*x)},mix=(a,b,u)=>a+(b-a)*u,states=P.shots.map(s=>({s,start:s.startFrame/30,endFrame:s.startFrame+Math.round(s.duration*30)}));let errors=[];
 const photoMeta=Object.fromEntries(P.assets.map(x=>[x.id,x])),actorMeta=Object.fromEntries((P.actors||[]).map(x=>[x.id,x]));
 function box(ctx,x,y,w,h,fill,r=0,stroke,sw=1.5){ctx.beginPath();ctx.roundRect(x,y,w,h,r);if(fill){ctx.fillStyle=fill;ctx.fill()}if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=sw;ctx.stroke()}}
 function line(ctx,x,y,x2,y2,color,w=2){ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(x2,y2);ctx.strokeStyle=color;ctx.lineWidth=w;ctx.stroke()}
 function circle(ctx,x,y,r,fill,stroke,w=2){ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);if(fill){ctx.fillStyle=fill;ctx.fill()}if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=w;ctx.stroke()}}
 function cover(ctx,im,x,y,w,h,biasY=.32,crop=[0,0,1,1]){const sw=crop[2]*im.width,sh=crop[3]*im.height,k=Math.max(w/sw,h/sh),cw=w/k,ch=h/k;ctx.save();ctx.beginPath();ctx.rect(x,y,w,h);ctx.clip();ctx.drawImage(im,crop[0]*im.width+(sw-cw)/2,crop[1]*im.height+(sh-ch)*biasY,cw,ch,x,y,w,h);ctx.restore()}
 function photo(ctx,id,x,y,w,h){const im=photos[id];if(im)cover(ctx,im,x,y,w,h,.32,photoMeta[id]?.crop||[0,0,1,1])}
 function halfBody(id){const a=actorMeta[id],im=photos[id];return Boolean(a&&im&&a.bbox[1]+a.bbox[3]>=im.height-16)}
 function drawCursor(ctx,x,y,hit=0){ctx.save();ctx.translate(x,y);if(hit>0)circle(ctx,0,0,14+26*(1-hit),null,p.accent,3.5);ctx.beginPath();ctx.moveTo(0,0);ctx.lineTo(0,38);ctx.lineTo(10,29);ctx.lineTo(20,48);ctx.lineTo(30,43);ctx.lineTo(21,25);ctx.lineTo(36,25);ctx.closePath();ctx.fillStyle=p.paper;ctx.fill();ctx.strokeStyle=p.ink;ctx.lineWidth=2;ctx.stroke();ctx.restore()}
 function standardTitle(ctx,cfg,maxBottom=430){
  let y=110;cfg.titleLines.forEach((t,i)=>{const size=cfg.titleSizes[i];ctx.save();ctx.font=VideoFonts.font(size,'heading');ctx.textBaseline='top';ctx.textAlign='left';const w=ctx.measureText(t).width;if(w>940||y+size>maxBottom)errors.push('Opening title needs reflow');if(i===cfg.titleLines.length-1)box(ctx,64,y+size*.74,w+24,size*.30,p.accent,6);ctx.strokeStyle=p.paper;ctx.lineWidth=6;ctx.strokeText(t,75,y);ctx.fillStyle=p.ink;ctx.fillText(t,75,y);ctx.restore();y+=size*1.06});
 }
 function openingWindow(ctx,s,local,cfg,u,ids){
  const g=ctx.createLinearGradient(0,0,W,H);g.addColorStop(0,p.bg);g.addColorStop(1,p.secondary);ctx.fillStyle=g;ctx.fillRect(0,0,W,H);
  ctx.save();ctx.strokeStyle=VideoAppearance.alpha(p.ink,.04);ctx.lineWidth=1;for(let x=-1200;x<1800;x+=84){ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x+1200,H);ctx.stroke()}ctx.restore();
  if(ids[2]){const y2=456+18*(1-u);OutfitInterface.windowFrame({c:ctx,x:216,y:y2,w:798,h:852,p,active:false,main:false});photo(ctx,ids[2],228,y2+12,774,828);box(ctx,228,y2+12,774,828,VideoAppearance.alpha(p.bg,.24))}
  if(ids[1]){const y1=482+24*(1-u);OutfitInterface.windowFrame({c:ctx,x:138,y:y1,w:832,h:868,p,active:false,main:false});photo(ctx,ids[1],150,y1+12,808,844);box(ctx,150,y1+12,808,844,VideoAppearance.alpha(p.bg,.14))}
  const wy=512+34*(1-u),ww=ids.length>1?868:950,wx=ids.length>1?60:65;
  OutfitInterface.windowFrame({c:ctx,x:wx,y:wy,w:ww,h:882,p,active:true,main:true});photo(ctx,ids[0],wx+14,wy+14,ww-28,854);
  if(local<1.1){const cu=ease(local/.55);drawCursor(ctx,mix(930,wx+ww-140,cu),mix(1240,wy+80,cu),Math.max(0,1-Math.abs(local-.55)*5))}
  standardTitle(ctx,cfg,428);
 }
 function openingCollage(ctx,s,local,cfg,u,ids){
  VideoAppearance.surface({P,c:ctx});OutfitInterface.collageStage({c:ctx,p,t:local,duration:s.duration});
  const cut=cutouts[ids[0]];
  if(cut&&ids.length>=2){
   ids.slice(1,3).forEach((id,i)=>{const w=368,h=430,x=i?86:68,y=452+i*462,ang=i?.052:-.058,eu=ease((local-i*.1)/.42);
    ctx.save();ctx.translate(x+w/2-45*(1-eu),y+h/2+24*(1-eu));ctx.rotate(ang);
    ctx.shadowColor=VideoAppearance.alpha(p.shadow,.2);ctx.shadowBlur=18;ctx.shadowOffsetY=9;
    OutfitInterface.photoFrame({c:ctx,w,h:h-46,p,desktop:false});ctx.shadowColor='transparent';
    photo(ctx,id,-w/2,-(h-46)/2,w,h-46);ctx.restore();
   });
   ctx.save();ctx.translate(736+36*(1-u),930);OutfitInterface.cutoutMat({c:ctx,w:620,h:960,p,angle:-.02});ctx.restore();
   const hb=halfBody(ids[0]),ch=hb?840:935,ck=ch/cut.height,cw=cut.width*ck,cx=734-cw/2+30*(1-u),cy=hb?1396-ch:456+32*(1-u),ol=outlines[ids[0]];
   ctx.save();if(hb){ctx.beginPath();ctx.rect(420,380,640,1016);ctx.clip()}
   ctx.shadowColor=VideoAppearance.alpha(p.shadow,.22);ctx.shadowBlur=18;ctx.shadowOffsetY=10;
   if(ol)ctx.drawImage(ol,cx-18*ck,cy-18*ck,(cut.width+36)*ck,(cut.height+36)*ck);
   ctx.shadowColor='transparent';ctx.drawImage(cut,cx,cy,cw,ch);ctx.restore();
  }else{
   const cards=ids.length===3?[[68,446,518,932,-.032],[566,446,442,448,.036],[562,922,446,454,-.028]]:ids.map((_,i)=>[72+(i%2)*476,448+Math.floor(i/2)*478,ids.length===1?936:454,ids.length<=2?920:452,(i%2?1:-1)*.034]);
   ids.forEach((id,i)=>{const [x,y,ww,hh,ang]=cards[i];ctx.save();ctx.translate(x+ww/2+40*(1-u),y+hh/2);ctx.rotate(ang);OutfitInterface.photoFrame({c:ctx,w:ww,h:hh-50,p,desktop:false});photo(ctx,id,-ww/2,-(hh-50)/2,ww,hh-50);ctx.restore()});
  }
  let y=104;cfg.titleLines.forEach((t,i)=>{const rawSz=cfg.titleSizes[i],sz=Math.round(rawSz*.88);ctx.save();ctx.font=VideoFonts.font(sz,'heading');ctx.textBaseline='top';ctx.textAlign='center';const w=ctx.measureText(t).width;if(w>920||y+sz>430)errors.push('Opening title needs reflow');
   ctx.translate(540,y+sz/2+18*(1-u));ctx.rotate(i%2?.022:-.024);
   ctx.shadowColor=VideoAppearance.alpha(p.shadow,.18);ctx.shadowBlur=12;ctx.shadowOffsetY=6;
   box(ctx,-w/2-30,-sz/2-10,w+60,sz+24,i?p.accent:p.paper,4,VideoAppearance.alpha(p.line,.7),1.5);ctx.shadowColor='transparent';
   if(!i){ctx.save();ctx.translate(-w*.28,-sz/2-12);ctx.rotate(-.08);box(ctx,-44,-10,96,22,VideoAppearance.alpha(p.accent,.62),2);ctx.restore()}
   ctx.fillStyle=i?p.accentInk:p.paperInk;ctx.fillText(t,0,-sz/2+2);ctx.restore();y+=sz+28;
  });
 }
 function openingEditorial(ctx,s,local,cfg,u,ids){
  VideoAppearance.surface({P,c:ctx});
  const bgScene=scenes[P.camera?.sceneId],cut=cutouts[ids[0]],hasStreet=Boolean(bgScene&&cut);
  const exit=hasStreet?Math.min(.58,s.duration*.2):0,exp=exit?ease((local-(s.duration-exit))/exit):0,leave=1-exp;
  ctx.save();ctx.globalAlpha=leave;
  line(ctx,68,74,1012,74,p.ink,2.2);line(ctx,68,82,1012,82,p.line,1);line(ctx,68,1808,1012,1808,p.line,1.5);
  const sub=ids.slice(1),sh=sub.length>=3?296:444,gap=sub.length>=3?318:476;
  sub.forEach((id,i)=>{const x=64-130*exp,y=446+i*gap;ctx.save();ctx.translate(x+146,y+sh/2);ctx.rotate(i%2?.028:-.028);ctx.shadowColor=VideoAppearance.alpha(p.shadow,.16);ctx.shadowBlur=16;ctx.shadowOffsetY=8;box(ctx,-152,-sh/2-10,304,sh+20,p.paper,4);ctx.shadowColor='transparent';photo(ctx,id,-142,-sh/2,284,sh);ctx.restore()});
  let ty=106;cfg.titleLines.forEach((t,i)=>{const size=cfg.titleSizes[i];ctx.save();ctx.font=VideoFonts.font(size,'heading');ctx.textBaseline='top';ctx.textAlign='left';const w=ctx.measureText(t).width;if(w>940||ty+size>430)errors.push('Opening title needs reflow');
   if(i===cfg.titleLines.length-1){ctx.fillStyle=p.accent;ctx.beginPath();ctx.moveTo(68,ty+size*.78);ctx.lineTo(84+w,ty+size*.73);ctx.lineTo(78+w,ty+size*.98);ctx.lineTo(64,ty+size*1.02);ctx.closePath();ctx.fill()}
   ctx.strokeStyle=p.paper;ctx.lineWidth=7;ctx.strokeText(t,74,ty);ctx.fillStyle=p.accent;ctx.fillText(t,79,ty+6);ctx.fillStyle=p.ink;ctx.fillText(t,74,ty);ctx.restore();ty+=size*1.04});
  ctx.save();ctx.translate(76,Math.min(418,ty+4));ctx.strokeStyle=p.accent;ctx.lineWidth=4.5;ctx.lineCap='round';ctx.beginPath();ctx.moveTo(0,0);ctx.bezierCurveTo(90,-7,195,5,280,-3);ctx.stroke();ctx.restore();
  ctx.restore();
  const baseX=ids.length>1?388:65,baseW=ids.length>1?626:950,cx=mix(baseX,0,exp)+28*(1-u)*leave,cy=mix(442,0,exp)+32*(1-u)*leave,cw=mix(baseW,W,exp),ch=mix(954,H,exp);
  if(leave>.01){ctx.save();ctx.globalAlpha=leave;ctx.shadowColor=VideoAppearance.alpha(p.shadow,.22);ctx.shadowBlur=24;ctx.shadowOffsetY=12;box(ctx,cx-12,cy-12,cw+24,ch+24,p.paper,6);ctx.restore()}
  if(hasStreet){
   ctx.save();ctx.beginPath();ctx.rect(cx,cy,cw,ch);ctx.clip();cover(ctx,bgScene,cx,cy,cw,ch,.52);
   const hb=halfBody(ids[0]),sh2=ch*(hb?.82:.74),sk=sh2/cut.height,sw2=cut.width*sk,sx=cx+(cw-sw2)/2,sy=hb?cy+ch-sh2+10:cy+ch*.14;
   if(!hb){ctx.save();ctx.translate(sx+sw2*.5,sy+sh2-2);ctx.scale(1,.12);const sg=ctx.createRadialGradient(0,0,1,0,0,sw2*.55);sg.addColorStop(0,'#17140b66');sg.addColorStop(1,'#17140b00');ctx.fillStyle=sg;ctx.fillRect(-sw2*.7,-sw2*.7,sw2*1.4,sw2*1.4);ctx.restore()}
   ctx.drawImage(cut,sx,sy,sw2,sh2);
   if(leave>.05){ctx.save();ctx.globalAlpha=leave*.85;for(const [dx,dy]of [[-1,-1],[1,-1],[-1,1],[1,1]]){const px=cx+cw/2+dx*(cw*.42),py=cy+ch/2+dy*(ch*.43);line(ctx,px,py,px-dx*24,py,'#fff',3);line(ctx,px,py,px,py-dy*24,'#fff',3)}ctx.restore()}
   if(exp>.3&&engines.camera){engines.camera.renderFrame(.0001);ctx.globalAlpha=ease((exp-.3)/.7);ctx.drawImage(engines.camera.canvas,0,0)}
   ctx.restore();
  }else photo(ctx,ids[0],cx,cy,cw,ch);
 }
 function openingSnapshot(ctx,s,local,cfg,u,ids){
  const bg=scenes[P.camera?.sceneId]||photos[ids[0]];
  const zk=1.06-.04*u;ctx.save();ctx.translate(W/2,H/2);ctx.scale(zk,zk);ctx.translate(-W/2,-H/2);cover(ctx,bg,0,0,W,H,.5);ctx.restore();
  const vg=ctx.createLinearGradient(0,0,0,H);vg.addColorStop(0,'#090b0ee0');vg.addColorStop(.23,'#090b0e70');vg.addColorStop(.74,'#090b0e38');vg.addColorStop(1,'#080a0de8');ctx.fillStyle=vg;ctx.fillRect(0,0,W,H);
  for(const xx of [W/3,W*2/3])line(ctx,xx,152,xx,1585,'#ffffff38',1.4);
  for(const yy of [640,1115])line(ctx,0,yy,W,yy,'#ffffff38',1.4);
  box(ctx,0,0,W,144,'#0a0c0fb8');circle(ctx,80,74,22,null,'#eee',2);line(ctx,72,58,65,76,'#eee',2);line(ctx,65,76,82,76,'#eee',2);line(ctx,82,76,74,92,'#eee',2);
  line(ctx,526,76,540,62,'#eee',3);line(ctx,540,62,554,76,'#eee',3);box(ctx,880,49,108,48,null,24,'#ddd',2);
  ctx.font=VideoFonts.font(25,'numeral');ctx.fillStyle='#eee';ctx.textAlign='center';ctx.textBaseline='middle';ctx.fillText('HDR',934,73);circle(ctx,1032,73,18,null,'#ddd',2);circle(ctx,1032,73,11,null,'#ddd',2);
  const fan=ease((local-.08)/.48);
  if(ids[1]){ctx.save();ctx.translate(mix(480,262,fan),mix(880,825,fan));ctx.rotate(-.115*fan);ctx.shadowColor='#00000055';ctx.shadowBlur=24;ctx.shadowOffsetY=12;box(ctx,-192,-255,384,524,'#fff',4);ctx.shadowColor='transparent';photo(ctx,ids[1],-174,-237,348,448);ctx.restore()}
  if(ids[2]){ctx.save();ctx.translate(mix(600,818,fan),mix(900,855,fan));ctx.rotate(.105*fan);ctx.shadowColor='#00000055';ctx.shadowBlur=24;ctx.shadowOffsetY=12;box(ctx,-192,-255,384,524,'#fff',4);ctx.shadowColor='transparent';photo(ctx,ids[2],-174,-237,348,448);ctx.restore()}
  const cut=cutouts[ids[0]],gl=glows[ids[0]];
  if(cut){
   const hb=halfBody(ids[0]),ch=hb?900:950,ck=ch/cut.height,cw=cut.width*ck,cx=540-cw/2,cy=hb?1395-ch:438+28*(1-u);
   ctx.save();if(hb){ctx.beginPath();ctx.rect(0,380,W,1015);ctx.clip()}
   if(gl)ctx.drawImage(gl,cx-64*ck,cy-64*ck,(cut.width+128)*ck,(cut.height+128)*ck);
   ctx.drawImage(cut,cx,cy,cw,ch);ctx.restore();
  }else{ctx.save();ctx.translate(540,910);box(ctx,-230,-310,460,620,'#fff',6);photo(ctx,ids[0],-212,-292,424,552);ctx.restore()}
  const focusU=ease((local-.1)/.4);
  for(const [sx,sy]of [[-1,-1],[1,-1],[-1,1],[1,1]]){const px=540+sx*mix(295,245,focusU),py=825+sy*mix(355,310,focusU);line(ctx,px,py,px-sx*38,py,p.accent,4);line(ctx,px,py,px,py-sy*38,p.accent,4)}
  let ty=158;cfg.titleLines.forEach((t,i)=>{const rawSz=cfg.titleSizes[i],sz=Math.round(rawSz*.86);ctx.save();ctx.font=VideoFonts.font(sz,'heading');ctx.textBaseline='top';ctx.textAlign='center';ctx.lineJoin='round';const w=ctx.measureText(t).width;if(w>940||ty+sz>425)errors.push('Opening title needs reflow');
   if(i===cfg.titleLines.length-1){box(ctx,540-w/2-22,ty-4,w+44,sz+14,p.accent,12);ctx.fillStyle=p.accentInk;ctx.fillText(t,540,ty+2)}
   else{ctx.shadowColor='#000000b0';ctx.shadowBlur=10;ctx.shadowOffsetY=4;ctx.strokeStyle='#111317';ctx.lineWidth=11;ctx.strokeText(t,540,ty);ctx.shadowColor='transparent';ctx.fillStyle='#fff';ctx.fillText(t,540,ty)}
   ctx.restore();ty+=sz+18;
  });
  box(ctx,0,1595,W,325,'#090b0ec4');ctx.font=VideoFonts.font(26,'numeral');ctx.textBaseline='middle';ctx.textAlign='center';
  ctx.fillStyle='#c4c5c5';ctx.fillText('视频',323,1640);ctx.fillStyle=p.accent;ctx.fillText('照片',540,1640);ctx.fillStyle='#c4c5c5';ctx.fillText('人像',758,1640);
  circle(ctx,540,1785,80,'#f4f4f1a6','#f6f6f3',3);circle(ctx,540,1785,67,'#f7f7f3');box(ctx,400,1884,280,7,'#fff9',4);
  if(local<.2){ctx.save();ctx.globalAlpha=(1-local/.2)*.55;box(ctx,0,0,W,H,'#fff');ctx.restore()}
 }
 function opening(ctx,s,local){
  const cfg=P.opening,u=ease(local/.45),ids=cfg.photoIds,kind=cfg.kind;
  if(kind==='window-reveal')openingWindow(ctx,s,local,cfg,u,ids);
  else if(kind==='photo-montage')openingCollage(ctx,s,local,cfg,u,ids);
  else if(kind==='snapshot-finder')openingSnapshot(ctx,s,local,cfg,u,ids);
  else openingEditorial(ctx,s,local,cfg,u,ids);
 }
 function packaging(ctx,s,local){
  VideoAppearance.decorations({P,c:ctx,decorationImages:decorations});OutfitInterface.ornaments({c:ctx,P,p,t:s.startFrame/30+local,shot:s});
  OutfitCaptions.paint({P,c:ctx,shot:s,local,errors,variant:'paper'});
  const shown=[];
  for(const b of P.visual.panels||[]){if(b.scene!==s.id||local<b.start||local>=b.end)continue;
   ctx.save();ctx.globalAlpha=ease((local-b.start)/.16);box(ctx,b.x,b.y,b.w,b.h,p.secondary,P.visual.radius||8);
   if(b.kind==='bubble'){ctx.fillStyle=p.secondary;ctx.beginPath();ctx.moveTo(b.x+26,b.y+b.h-2);ctx.lineTo(b.x+42,b.y+b.h+15);ctx.lineTo(b.x+67,b.y+b.h-2);ctx.fill()}
   ctx.font=VideoFonts.font(b.size||44,'body');ctx.textAlign='left';ctx.textBaseline='top';ctx.fillStyle=p.secondaryInk;let y=b.y+18,row='';
   const draw=()=>{if(y+(b.size||44)>b.y+b.h-10)errors.push('Packaging text does not fit its panel');ctx.fillText(row,b.x+20,y);y+=(b.size||44)*1.25;row=''};
   for(const ch of b.text){if(ch==='\n'){draw();continue}if(row&&ctx.measureText(row+ch).width>b.w-40)draw();row+=ch}if(row)draw();ctx.restore();shown.push(b.text);
  }window.packagingState={captions:window.captionState,panels:shown};
 }
 function stage(state,local,index){
  const canvas=buffers[index],z=canvas.getContext('2d'),s=state.s;z.setTransform(1,0,0,1,0,0);z.clearRect(0,0,W,H);
  if(s.function==='opening')opening(z,s,local);
  else{const engine=engines[s.design.mechanism],r=engine.renderFrame(P.componentOffsets[s.id]+local+1e-7);errors.push(...r.errors);z.drawImage(engine.canvas,0,0)}
  packaging(z,s,local);return canvas;
 }
 function renderFrame(t){
  errors=[];t=Math.min(P.duration-.00001,Math.max(0,t));const frame=Math.floor(t*30+1e-6),i=Math.max(0,states.findIndex(x=>frame<x.endFrame)),state=states[i],s=state.s,local=t-state.start;
  const cue=P.global.music.transitions.find(x=>x.frame===s.startFrame),tr=cue?cue.frames/30:0,u=tr?ease(local/tr):1;
  c.setTransform(1,0,0,1,0,0);c.clearRect(0,0,W,H);
  if(i&&local<tr){const prior=states[i-1],old=stage(prior,prior.s.duration-.00001,0),next=stage(state,local,1),effect=cue.effect;c.drawImage(old,0,0);c.save();
   if(effect==='crossfade'){c.globalAlpha=u;c.drawImage(next,0,0)}
   else if(effect==='slide-left'||effect==='slide-right'){const d=effect==='slide-left'?1:-1;c.clearRect(0,0,W,H);c.drawImage(old,-d*u*W,0);c.drawImage(next,d*(1-u)*W,0)}
   else if(effect==='paper-wipe'){c.beginPath();c.moveTo(0,0);c.lineTo(W*u+24,0);for(let j=0;j<=48;j++)c.lineTo(W*u+(j*13%19)-10,H*j/48);c.lineTo(0,H);c.closePath();c.clip();c.drawImage(next,0,0)}
   else if(effect==='shutter'){c.globalAlpha=u;c.drawImage(next,0,0);c.globalAlpha=Math.sin(u*Math.PI)*.65;c.fillStyle=p.paper;c.fillRect(0,0,W,H)}
   else c.drawImage(next,0,0);c.restore();
  }else c.drawImage(stage(state,local,1),0,0);
  window.renderErrors=[...errors];window.sceneState={id:s.id,kind:s.function,mechanism:s.design?.mechanism||P.opening.kind};window.compositionState={part:i?'scene':'opening',scene:s.id,transition:cue?.effect||null,transitionProgress:u,globalMusic:true,globalVisual:true};return{errors:[...errors],shot:s.id,time:t};
 }
 async function boot(){
  await VideoFonts.load(P);Object.assign(decorations,await VideoAppearance.loadDecorations(P));
  await Promise.all(P.assets.map(async a=>{const im=new Image;im.src=a.src;await im.decode();photos[a.id]=im}));
  await Promise.all((P.locations||[]).map(async l=>{const im=new Image;im.src=l.src;await im.decode();scenes[l.id]=im}));
  await Promise.all((P.actors||[]).filter(a=>a.cutout).map(async a=>{const im=new Image;im.src=a.cutout;await im.decode();cutouts[a.id]=im;
   const o=document.createElement('canvas');o.width=im.width+36;o.height=im.height+36;const oz=o.getContext('2d');for(let j=0;j<16;j++){const ang=j*Math.PI/8;oz.drawImage(im,18+Math.cos(ang)*14,18+Math.sin(ang)*14)}oz.globalCompositeOperation='source-in';oz.fillStyle=p.paper;oz.fillRect(0,0,o.width,o.height);outlines[a.id]=o;
   const pad=64,m=document.createElement('canvas');m.width=im.width+pad*2;m.height=im.height+pad*2;const mz=m.getContext('2d');for(let j=0;j<16;j++){const ang=j*Math.PI/8;mz.drawImage(im,pad+Math.cos(ang)*7,pad+Math.sin(ang)*7)}mz.globalCompositeOperation='source-in';mz.fillStyle='#fff';mz.fillRect(0,0,m.width,m.height);
   const gl=document.createElement('canvas');gl.width=m.width;gl.height=m.height;const gz=gl.getContext('2d');gz.shadowColor='#fff';gz.shadowBlur=24;gz.drawImage(m,0,0);glows[a.id]=gl;
  }));
  for(const [key,plan]of Object.entries(P.componentPlans)){const canvas=document.createElement('canvas');canvas.width=W;canvas.height=H;const engine=OutfitStageFactories[key](plan,canvas);await engine.boot();engines[key]=engine}
  window.renderFrame=renderFrame;window.ready=true;renderFrame(0);
  let playing=false,pos=0,anchor=0;const seek=document.getElementById('seek');seek.max=P.duration;document.getElementById('toggle').onclick=()=>{playing=!playing;if(pos>=P.duration)pos=0;anchor=performance.now()-pos*1000};seek.oninput=()=>{playing=false;pos=+seek.value;renderFrame(pos)};
  function tick(now){if(playing){pos=Math.min(P.duration,(now-anchor)/1000);renderFrame(pos);if(pos>=P.duration)playing=false}seek.value=pos;document.getElementById('toggle').textContent=playing?'暂停':'播放';document.getElementById('time').value=pos.toFixed(1)+' / '+P.duration+'s';requestAnimationFrame(tick)}requestAnimationFrame(tick);
 }return{boot};
})();

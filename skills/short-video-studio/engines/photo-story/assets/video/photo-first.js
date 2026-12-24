/* Photo-led desktop and paper designs; shared captions carry the short explanation. */
window.OutfitVideo=(()=>{
 const P=window.OUTFIT_MOVIE,C=document.querySelector('canvas'),c=C.getContext('2d'),A={},errors=[],W=1080,H=1920,p=P.visual.palette;
 const desktop=P.style==='item-selector',ui=OutfitInterface,clamp=(v,a=0,b=1)=>Math.max(a,Math.min(b,v)),ease=v=>1-Math.pow(1-clamp(v),4),smooth=v=>{v=clamp(v);return v*v*(3-2*v)},mix=(a,b,u)=>a+(b-a)*u;
 const states=[];let duration=0;for(const s of P.shots){states.push({s,start:duration,end:duration+s.duration});duration+=s.duration}
 const actor=id=>P.actors.find(a=>a.id===id),halfBody=id=>{const a=actor(id),src=A[id+'-photo'];return Boolean(a&&src&&a.bbox[1]+a.bbox[3]>=src.height-16)};let decorationImages={},frameClock=0,frameSpan=0,frameIndex=0;const backdropCache={},backdropBlend=document.createElement('canvas');backdropBlend.width=324;backdropBlend.height=576;
 function rect(x,y,w,h,fill,r=0,stroke){c.beginPath();c.roundRect(x,y,w,h,r);if(fill){c.fillStyle=fill;c.fill()}if(stroke){c.strokeStyle=stroke;c.lineWidth=1.5;c.stroke()}}
 function line(x,y,x2,y2,color=p.ink,width=2){c.beginPath();c.moveTo(x,y);c.lineTo(x2,y2);c.strokeStyle=color;c.lineWidth=width;c.stroke()}
 function word(s,x,y,width=850,size=30,pill=false){if(!s)return;c.save();c.font=VideoFonts.font(size,'body');c.textAlign='left';c.textBaseline='top';const rows=[];let buf='';for(const ch of String(s)){if(ch==='\n'||buf&&c.measureText(buf+ch).width>width-(pill?30:0)){rows.push(buf);buf=ch==='\n'?'':ch}else buf+=ch}if(buf)rows.push(buf);const lh=size*1.3,tw=Math.max(...rows.map(r=>c.measureText(r).width)),th=rows.length*lh;if(pill){c.shadowColor=VideoAppearance.alpha(p.shadow,.16);c.shadowBlur=10;c.shadowOffsetY=4;rect(x-4,y-7,Math.min(width+8,tw+34),th+12,VideoAppearance.alpha(p.paper,.94),8,VideoAppearance.alpha(p.line,.75));c.shadowColor='transparent';rect(x-4,y-7,6,th+12,p.accent,3)}c.fillStyle=pill?p.paperInk:p.ink;rows.forEach((r,i)=>c.fillText(r,pill?x+14:x,y+i*lh));if(y+th>1480)errors.push('Image label exceeds photo area');c.restore()}
 function photo(im,r,x,y,w,h){r=r||[0,0,im.width,im.height];const k=Math.max(w/r[2],h/r[3]),cw=w/k,ch=h/k;c.save();c.beginPath();c.rect(x,y,w,h);c.clip();c.drawImage(im,r[0]+(r[2]-cw)/2,r[1]+(r[3]-ch)/2,cw,ch,x,y,w,h);c.restore()}
 function paper(x,y,w,h,fill){c.fillStyle=fill;c.beginPath();c.moveTo(x,y);for(let i=0;i<=32;i++)c.lineTo(x+w*i/32,y+i*13%9);c.lineTo(x+w,y+h);for(let i=32;i>=0;i--)c.lineTo(x+w*i/32,y+h-i*17%9);c.closePath();c.fill()}
 function frame(x,y,w,h,angle,fn,active=true){
  const order=frameIndex++,moving=P.visual.cardMotion!==false,e=ease((frameClock-order*.045)/.34),leave=smooth((frameClock-frameSpan+.18)/.18),bounce=Math.sin(clamp((frameClock-order*.045)/.34)*Math.PI)*(1-e),float=moving?Math.sin(frameClock*1.55+order*.9)*3:0;
  const dy=moving?(1-e)*58+float-leave*10:0,dx=moving?(1-e)*(order%2?24:-24):0,rotation=angle+(moving?(desktop?0:(1-e)*(order%2?-.055:.055)+Math.sin(frameClock*1.1+order)*.003):0),scale=moving?mix(.95,1,e)+bounce*.035:1;
  c.save();c.translate(x+w/2+dx,y+h/2+dy);c.rotate(rotation);c.scale(scale,scale);c.translate(-x-w/2,-y-h/2);
  if(desktop){ui.windowFrame({c,x,y,w,h,p,active,main:w>800})}else{
   c.save();c.shadowColor=VideoAppearance.alpha(p.shadow,.19);c.shadowBlur=18;c.shadowOffsetY=10;paper(x-16,y-18,w+32,h+42,p.paper);c.restore();
   c.save();c.translate(x+w*.2,y-12);c.rotate(-.09);rect(-42,-12,115,28,VideoAppearance.alpha(p.accent,.55));c.restore();
  }
  c.save();c.beginPath();c.rect(x,y,w,h);c.clip();fn();c.restore();c.restore();
  window.cardMotionState={enabled:moving,order,dy,dx,rotation,scale};
 }
 function focus(s,local){const at=s.selectAt===undefined?null:s.selectAt+(s.transition||0),selected=s.selected||s.actorIds[0],first=at!==null&&local<at?(s.actorIds.find(id=>id!==selected)||selected):selected;return s.displayCycle?.filter(v=>local>=v.at).at(-1)?.actor||first}
 function blurPlate(id){if(backdropCache[id])return backdropCache[id];const src=A[id+'-photo'],plate=document.createElement('canvas');plate.width=324;plate.height=576;const z=plate.getContext('2d'),k=Math.max(plate.width/src.width,plate.height/src.height)*1.15;
  z.filter='blur(13px) saturate(.7)';z.drawImage(src,(plate.width-src.width*k)/2,(plate.height-src.height*k)/2,src.width*k,src.height*k);backdropCache[id]=plate;return plate;
 }
 function backdrop(s,local,state,t){const cfg=P.visual.backdrop||{},enabled=cfg.enabled!==false;if(!enabled){window.backdropState={enabled:false};return}
  const id=focus(s,local),previous=states[states.indexOf(state)-1],prior=previous?focus(previous.s,previous.s.duration):id,u=previous?smooth(local/.35):1,scale=1.08+.018*Math.sin(t*.35),dx=Math.sin(t*.22)*15,dy=Math.cos(t*.21)*12;
  const z=backdropBlend.getContext('2d');z.clearRect(0,0,324,576);z.globalAlpha=1;z.drawImage(blurPlate(prior),0,0);if(prior!==id){z.globalAlpha=u;z.drawImage(blurPlate(id),0,0)}z.globalAlpha=1;
  c.save();c.translate(W/2+dx,H/2+dy);c.scale(scale,scale);c.globalAlpha=cfg.opacity??.82;c.drawImage(backdropBlend,-W/2,-H/2,W,H);c.restore();
  c.fillStyle=VideoAppearance.alpha(p.bg,.32);c.fillRect(0,0,W,H);const v=c.createLinearGradient(0,0,0,H);v.addColorStop(0,VideoAppearance.alpha(p.paper,.18));v.addColorStop(.7,VideoAppearance.alpha(p.paper,.02));v.addColorStop(1,VideoAppearance.alpha(p.paper,.48));c.fillStyle=v;c.fillRect(0,0,W,H);
  window.backdropState={enabled:true,actor:id,previous:prior,blend:u,scale,dx,dy};
 }
 function subject(id,x,y,height,{alpha=1,white=!desktop,view='whole',local=0,zoom,bottom,slide=0}={}){const im=A[id+'-cutout'];let extra=zoom??(view==='upper'?1.34:view==='return'?mix(1.34,1,smooth(local/.8)):1),k=height/im.height*extra,w=im.width*k,yy=(bottom!==undefined&&halfBody(id)?bottom-height*extra+6:y)+slide;
  c.save();c.globalAlpha*=alpha;if(white){const b=18;const glow=A[id+'-outline'];c.drawImage(glow,x-w/2-b*k,yy-b*k,(im.width+b*2)*k,(im.height+b*2)*k)}c.drawImage(im,x-w/2,yy,w,height*extra);c.restore();
 }
 function scene(s,local,x,y,w,h){const sid=s.sceneId||P.camera?.sceneId,im=A['scene-'+sid];if(im)photo(im,null,x,y,w,h);else rect(x,y,w,h,p.secondary);}
 function cursor(x,y,hit){c.save();c.translate(x,y);if(hit>0){c.strokeStyle=p.accent;c.lineWidth=4;c.beginPath();c.arc(0,0,14+30*(1-hit),0,Math.PI*2);c.stroke()}c.beginPath();c.moveTo(0,0);c.lineTo(0,40);c.lineTo(11,30);c.lineTo(22,50);c.lineTo(32,45);c.lineTo(23,26);c.lineTo(38,26);c.closePath();c.fillStyle=p.paper;c.fill();c.strokeStyle=p.ink;c.lineWidth=2;c.stroke();c.restore()}
 function gallery(s,local){const ids=s.actorIds,at=s.selectAt===undefined?null:s.selectAt+(s.transition||0),selected=s.selected||ids[0],focus=at!==null&&local<at?(ids.find(id=>id!==selected)||selected):selected,cycle=s.displayCycle?.filter(v=>local>=v.at).at(-1),main=cycle?.actor||focus,others=ids.filter(id=>id!==main);
  frame(76,195,928,1195,desktop?0:-.026,()=>{scene(s,local,76,195,928,1195);const e=ease(local/.35);subject(main,540,215,1150,{alpha:e,local,bottom:1390,slide:55*(1-e)})});
  others.forEach((id,j)=>{const x=desktop?75:80+j*195,y=desktop?1030-j*195:1085+(j%2?42:0),w=desktop?150:168,h=desktop?180:205;
   frame(x,y,w,h,desktop?0:(j%2?.05:-.06),()=>{rect(x,y,w,h,p.paper);const im=A[id+'-cutout'],k=Math.min((w-12)/im.width,(h-10)/im.height),ty=halfBody(id)?y+h-im.height*k+2:y+6;c.drawImage(im,x+(w-im.width*k)/2,ty,im.width*k,im.height*k)},false);
   if(s.function==='advice')word(s.items[ids.indexOf(id)].text,x+2,y+h+14,w+12,26,true);
  });
  if(s.function==='advice')word(s.items[ids.indexOf(main)].text,620,1308,360,31,true);
  if(desktop&&at!==null&&local<at+.3&&others.length){const j=Math.max(0,others.indexOf(selected));cursor(mix(970,150,ease(local/at)),mix(1420,1120-j*195,ease(local/at)),Math.max(0,1-Math.abs(local-at)*6))}
  window.photoSelectionState={actor:main,selected:at!==null&&local>=at};
 }
 function look(s,local){const id=s.actorIds[0],entry=ease(local/.33),angle=desktop?0:mix(-.06,-.024,entry),zoom=s.view||'whole';
  if(!desktop){c.save();c.globalAlpha=.5;frame(115,178,875,1195,.032,()=>scene(s,local,115,178,875,1195));c.restore()}
  const clickZoom=desktop&&zoom==='upper'?mix(1,1.34,ease((local-.65)/.45)):undefined;
  frame(76,195,928,1195,angle,()=>{scene(s,local,76,195,928,1195);subject(id,540+38*(1-entry),208,1165,{alpha:entry,view:zoom,local,zoom:clickZoom,bottom:1390,slide:35*(1-entry)})},!desktop||zoom!=='upper'||local>=.65);
  if(desktop&&zoom==='upper'&&local<.95)cursor(mix(990,540,ease(local/.65)),mix(1430,580,ease(local/.65)),Math.max(0,1-Math.abs(local-.65)*6));
  window.photoZoomState={actor:id,scale:clickZoom??1,clicked:local>=.65};
  if(desktop&&s.function==='confirm'&&s.button){const at=s.button.at+(s.transition||0),hit=local>=at;rect(355,1300,370,78,hit?p.accent:p.paper,6,p.line);word(hit?s.button.after:s.button.label,385,1320,315,32);if(local<at+.3)cursor(mix(940,620,ease(local/at)),mix(1420,1340,ease(local/at)),Math.max(0,1-Math.abs(local-at)*6))}
 }
 function detail(s,local){const id=s.actorIds[0],hb=halfBody(id),ly=hb?335:215,lh=hb?865:1145;
  frame(62,ly,465,lh,desktop?0:-.032,()=>{scene(s,local,62,ly,465,lh);const im=A[id+'-cutout'],h=hb?Math.min(790,480/im.width*im.height):Math.min(1095,430/im.width*im.height);subject(id,294,ly+25,h,{local,bottom:ly+lh})});
  const ds=s.details;ds.forEach((d,j)=>{const h=ds.length===1?770:455,w=436,x=576,y=ds.length===1?275:205+j*555,entry=ease((local-.18-j*.18)/.33);
   c.save();c.globalAlpha=entry;frame(x,y,w,h,desktop?0:j%2?-.04:.036,()=>photo(A[id+'-photo'],d.rect,x,y,w,h));word(d.label,x+6,y+h+20,w-12,28,true);c.restore();
   if(desktop&&local>.2&&local<1.0)cursor(x+90,y+80,Math.max(0,1-Math.abs(local-.45)*5));
  });
 }
 function compare(s,local){s.actorIds.forEach((id,j)=>{const x=58+j*495,y=215,w=470,h=1045,hb=halfBody(id);
   frame(x,y,w,h,desktop?0:j? .024:-.024,()=>{scene(s,local,x,y,w,h);const im=A[id+'-cutout'],a=actor(id),height=hb?Math.min(820,495/im.width*im.height):Math.min(995,425/im.width*im.height),baseY=hb?y+h-height+6:y+20;
    if(s.zoom){const z=s.zoom,u=smooth((local-z.at)/.45)*(1-smooth((local-z.until)/.45)),k0=height/im.height,k=k0*mix(1,z.scale,u),f=z.focus[id],px=f[0]-a.bbox[0],py=f[1]-a.bbox[1];
     const dx=mix(x+w/2-im.width*k0/2,x+w/2-px*k,u),dy=mix(baseY,y+h*.45-py*k,u);c.drawImage(im,dx,dy,im.width*k,im.height*k);window.compareZoomState={actors:s.actorIds,scale:k/k0,u};
    }else subject(id,x+w/2,y+20,height,{local,bottom:y+h});
   });
   word(s.items[j].text,x+8,1282,w-16,29,true);
  });
 }
 function renderFrame(t){errors.length=0;t=clamp(t,0,P.duration-.00001);const state=states.find(s=>t<s.end)||states.at(-1),s=state.s,local=t-state.start;
  frameClock=local;frameSpan=s.duration;frameIndex=0;
  c.save();c.setTransform(1,0,0,1,0,0);c.clearRect(0,0,W,H);VideoAppearance.surface({P,c});
  if(desktop){const grad=c.createLinearGradient(0,0,W,H);grad.addColorStop(0,p.bg);grad.addColorStop(1,p.secondary);c.fillStyle=grad;c.fillRect(0,0,W,H)}
  else{c.save();c.globalAlpha=.45;paper(-10,1750,1100,150,p.secondary);c.restore()}
  backdrop(s,local,state,t);
  VideoAppearance.decorations({P,c,decorationImages});ui.ornaments({c,P,p,t,shot:s});
  if(s.function==='overview'||s.function==='advice')gallery(s,local);
  else if(s.function==='detail')detail(s,local);
  else if(s.function==='compare')compare(s,local);
  else look(s,local);
  OutfitCaptions.paint({P,c,shot:s,local,errors,variant:'paper'});c.restore();window.renderErrors=[...errors];window.photoFirstState={function:s.function,actors:s.actorIds,style:P.style,photoBounds:[76,200,928,1220]};return{errors:[...errors],shot:s.id,time:t};
 }
 async function boot(){await VideoFonts.load(P);decorationImages=await VideoAppearance.loadDecorations(P);
  await Promise.all((P.scenes||[]).map(async s=>{const im=new Image;im.src=s.src;await im.decode();A['scene-'+s.id]=im}));
  await Promise.all(P.actors.map(async a=>{for(const k of ['photo','cutout']){const im=new Image;im.src=a[k];await im.decode();A[a.id+'-'+k]=im}
   const im=A[a.id+'-cutout'],o=document.createElement('canvas');o.width=im.width+36;o.height=im.height+36;const z=o.getContext('2d');for(let j=0;j<16;j++){const a=j*Math.PI/8;z.drawImage(im,18+Math.cos(a)*14,18+Math.sin(a)*14)}z.globalCompositeOperation='source-in';z.fillStyle=p.paper;z.fillRect(0,0,o.width,o.height);A[a.id+'-outline']=o;
  }));window.renderFrame=renderFrame;window.fontReport=window.videoFontReport;window.ready=true;renderFrame(0);
  let playing=false,pos=0,anchor=0;const seek=document.getElementById('seek');seek.max=P.duration;document.getElementById('toggle').onclick=()=>{if(pos>=P.duration)pos=0;playing=!playing;anchor=performance.now()-pos*1000};seek.oninput=e=>{playing=false;pos=+e.target.value;renderFrame(pos)};
  function tick(now){if(playing){pos=Math.min(P.duration,(now-anchor)/1000);renderFrame(pos);if(pos>=P.duration)playing=false}seek.value=pos;document.getElementById('toggle').textContent=playing?'暂停':'播放';document.getElementById('time').value=`${pos.toFixed(1)} / ${P.duration}s`;requestAnimationFrame(tick)}requestAnimationFrame(tick);
 }
 return{P,boot};
})();

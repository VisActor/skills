/* Editorial snapshots: live camera -> detached photo -> next look. */
window.OutfitVideo=(()=>{
 const P=window.OUTFIT_MOVIE,C=document.querySelector('canvas'),c=C.getContext('2d'),W=1080,H=1920,A={},errors=[];
 const bgCanvas=document.createElement('canvas');bgCanvas.width=W;bgCanvas.height=H;const b=bgCanvas.getContext('2d');
 const clamp=(v,a=0,z=1)=>Math.max(a,Math.min(z,v)),smooth=v=>{v=clamp(v);return v*v*(3-2*v)},ease=v=>1-Math.pow(1-clamp(v),4),mix=(a,z,u)=>a+(z-a)*u;
 const states=[];let elapsed=0;for(const shot of P.shots){states.push({...shot,start:elapsed});elapsed+=shot.duration}
 const actor=id=>P.actors.find(a=>a.id===id),pal=P.visual.palette;
 function box(ctx,x,y,w,h,fill,r=0,stroke){ctx.beginPath();ctx.roundRect(x,y,w,h,r);if(fill){ctx.fillStyle=fill;ctx.fill()}if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=2;ctx.stroke()}}
 function line(ctx,x,y,x2,y2,color,width=2){ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(x2,y2);ctx.strokeStyle=color;ctx.lineWidth=width;ctx.stroke()}
 function circle(ctx,x,y,r,fill,stroke,width=2){ctx.beginPath();ctx.arc(x,y,r,0,Math.PI*2);if(fill){ctx.fillStyle=fill;ctx.fill()}if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=width;ctx.stroke()}}
 function word(ctx,s,x,y,size=30,color='#fff',align='left'){ctx.font=VideoFonts.font(size,'numeral');ctx.fillStyle=color;ctx.textBaseline='middle';ctx.textAlign=align;ctx.fillText(s,x,y)}
 function imageCover(ctx,im,x,y,w,h,focal=.5){const k=Math.max(w/im.width,h/im.height),iw=im.width*k,ih=im.height*k;ctx.save();ctx.beginPath();ctx.rect(x,y,w,h);ctx.clip();ctx.drawImage(im,x+(w-iw)*focal,y+(h-ih)*.5,iw,ih);ctx.restore()}
 function geometry(shot,local,bottom=H,lift=0){const id=shot.actorIds[0],im=A[id+'-cutout'],a=actor(id),src=A[id+'-photo'],hb=Boolean(a&&src&&a.bbox[1]+a.bbox[3]>=src.height-16);
  let zoom=(shot.view==='whole'||!shot.view)?1:shot.view==='upper'?1.22:mix(1.22,1,smooth((local-.05)/.8));
  const settle=1+.05*Math.exp(-local*8)*Math.cos(local*13),base=hb?mix(1460,1150,lift):(P.videoText?1190:1420),h=base*zoom*settle,k=h/im.height;
  const center=540+(shot.view==='upper'?Math.sin(local*1.5)*10:Math.sin(local*1.1)*8),rawY=shot.view==='upper'?168:P.videoText?185:215;
  const y=hb?bottom-h+24:rawY-48*(1-ease(local/.24));
  return{id,k,x:center-im.width*k/2,y,h,hb,bottom};
 }
 function scenePlate(shot,local,gridAlpha=1){b.clearRect(0,0,W,H);const im=A['scene-'+(shot.sceneId||P.camera.sceneId)];
  const k=Math.max(W/im.width,H/im.height)*1.12*(1+.025*smooth(local/.9));
  const x=(W-im.width*k)/2+Math.sin(local*1.7+shot.start)*11,y=(H-im.height*k)/2;
  b.drawImage(im,x,y,im.width*k,im.height*k);
  if(gridAlpha>.02){b.save();b.globalAlpha=gridAlpha;for(const xx of [W/3,W*2/3])line(b,xx,170,xx,1585,'#ffffff64',1.5);for(const yy of [610,1085])line(b,0,yy,W,yy,'#ffffff64',1.5);b.restore()}
  return bgCanvas;
 }
 function gridFocus(ctx,local){const u=ease((local-.12)/.4),fade=1-smooth((local-.72)/.26);if(local<.12||fade<=0)return;
  const x=540,y=600,w=mix(600,540,u),h=mix(830,710,u),d=46;ctx.save();ctx.globalAlpha=fade;
  for(const [sx,sy]of [[-1,-1],[1,-1],[-1,1],[1,1]]){const xx=x+sx*w/2,yy=y+sy*h/2;line(ctx,xx,yy,xx-sx*d,yy,'#fff',4);line(ctx,xx,yy,xx,yy-sy*d,'#fff',4)}ctx.restore();
 }
 function cameraUI(ctx,shot,local){box(ctx,0,0,W,168,'#0c0e10b3');box(ctx,0,1590,W,330,'#0b0c0f96');
  circle(ctx,80,78,23,null,'#eee',2);line(ctx,72,61,65,80,'#eee',2);line(ctx,65,80,82,80,'#eee',2);line(ctx,82,80,74,96,'#eee',2);line(ctx,62,57,98,100,'#eee',2);
  line(ctx,526,78,540,64,'#eee',3);line(ctx,540,64,554,78,'#eee',3);box(ctx,880,51,108,50,null,25,'#ddd');word(ctx,'HDR',934,76,26,'#ddd','center');
  circle(ctx,1032,77,19,null,'#ddd',2);circle(ctx,1032,77,12,null,'#ddd',2);
  word(ctx,'视频',323,1638,26,'#c4c5c5','center');word(ctx,'照片',540,1638,27,pal.accent,'center');word(ctx,'人像',758,1638,26,'#c4c5c5','center');
  circle(ctx,540,1785,82,'#f4f4f1a6','#f6f6f3',3);circle(ctx,540,1785,69,'#f7f7f3');
  const a=actor(shot.actorIds[0]);ctx.save();ctx.beginPath();ctx.roundRect(76,1734,96,96,12);ctx.clip();imageCover(ctx,A[a.id+'-photo'],76,1734,96,96);ctx.restore();
  circle(ctx,967,1785,33,null,'#eee',3);line(ctx,941,1788,940,1773,'#eee',3);line(ctx,940,1773,955,1777,'#eee',3);line(ctx,992,1782,993,1796,'#eee',3);line(ctx,993,1796,978,1791,'#eee',3);
  box(ctx,400,1884,280,7,'#fff9',4);
 }
 function subject(ctx,g,{alpha=1,dy=0,ghost=false,scale=1,clipCard}={}){const im=A[g.id+'-cutout'],glow=A[g.id+'-glow'],pad=80,k=g.k*scale,w=im.width*k,h=im.height*k,x=g.x-(w-im.width*g.k)/2,y=g.y+dy;
  ctx.save();if(clipCard){ctx.translate(W/2,H/2);ctx.rotate(clipCard.angle);ctx.translate(-W/2,-H/2);ctx.beginPath();ctx.rect(clipCard.x,-200,clipCard.w,clipCard.y+clipCard.h+200);ctx.clip();ctx.translate(W/2,H/2);ctx.rotate(-clipCard.angle);ctx.translate(-W/2,-H/2)}ctx.globalAlpha*=alpha;ctx.drawImage(glow,x-pad*k,y-pad*k,(im.width+pad*2)*k,(im.height+pad*2)*k);if(!ghost)ctx.drawImage(im,x,y,w,h);ctx.restore();
 }
 function paperFrame(plate,x,y,w,h,angle,alpha=1,{torn=false}={}){c.save();c.globalAlpha*=alpha;c.translate(x+w/2,y+h/2);c.rotate(angle);
  c.shadowColor='#10121826';c.shadowBlur=22;c.shadowOffsetY=14;box(c,-w/2-20,-h/2-20,w+40,h+40,'#fff',0);c.shadowColor='transparent';
  if(torn){c.beginPath();c.moveTo(-w/2,-h/2);for(let j=0;j<=40;j++)c.lineTo(w/2-(j*13%15),-h/2+h*j/40);c.lineTo(-w/2,h/2);c.closePath();c.clip()}
  c.drawImage(plate,-w/2,-h/2,w,h);c.restore();
 }
 function renderShot(t,shot,index){const local=(t-shot.start)/shot.duration*2;
  const lift=smooth((local-.85)/.55),uiFade=1-smooth((local-.58)/.38),exit=index===P.shots.length-1?0:smooth((local-1.72)/.28),angle=(index%2?-.046:.036)*lift;
  const scale=mix(1,.76,lift),w=W*scale,h=H*scale,x=(W-w)/2+(index%2?-14:20)*lift,y=mix(0,138,lift)+(index%2?12:-8)*lift;
  const plate=scenePlate(shot,local,uiFade),cardBottom=y+h,g=geometry(shot,local,cardBottom,lift);
  box(c,0,0,W,H,pal.bg);
  // During the paper pull, a second camera sheet continues its direction underneath.
  const isolation=shot.paperTransition==='isolate'?smooth((local-.86)/.16)*(1-smooth((local-1.25)/.22)):0;
  if(lift>.02){paperFrame(plate,x+mix(80,-90,exit),y-65,w,h,-angle*.6,Math.min(.45,lift)*.7*(1-isolation));}
  c.save();c.globalAlpha=1-isolation;c.translate(W/2,H/2);c.rotate(angle);c.translate(-W/2,-H/2);
  c.save();c.shadowColor='#10121826';c.shadowBlur=25;c.shadowOffsetY=14;box(c,x-18*lift,y-18*lift,w+36*lift,h+36*lift,'#fff');c.restore();
  c.drawImage(plate,x,y,w,h);
  if(uiFade>.01){c.save();c.globalAlpha*=uiFade;c.translate(x,y);c.scale(scale,scale);cameraUI(c,shot,local);gridFocus(c,local);c.restore();}c.restore();
  // The cutout remains continuous when its photograph peels into the white page.
  const slip=local<.18?(1-ease(local/.18))*(g.hb?36:105):0,clipCard=g.hb?{x,y,w,h,angle}:null;
  if(local<.16){for(let j=3;j>=1;j--)subject(c,g,{alpha:.08/j,dy:slip-j*32,scale:1+j*.016,clipCard});}
  subject(c,g,{dy:slip,clipCard});
  // Acceleration and overlap create the shutter-to-sheet transition, rather than a fade.
  if(exit>0){
   if(shot.paperTransition==='tear'){
    c.save();c.beginPath();c.moveTo(W,0);c.lineTo(W*(1-exit),0);for(let j=0;j<=45;j++)c.lineTo(W*(1-exit)+(j*17%21),H*j/45);c.lineTo(W,H);c.closePath();c.clip();box(c,0,0,W,H,'#fff');c.drawImage(plate,110-130*exit,100,W*.85,H*.85);c.restore();
   }else if(shot.paperTransition==='fold'){
    box(c,0,0,W,H,'#111');subject(c,g,{scale:mix(1,.92,ease(exit)),dy:45*exit});
   }else{
    for(let j=0;j<4;j++){c.save();c.globalAlpha=.09*(j+1)*exit;const k=1+(j+1)*exit*.065;c.translate(540,960);c.scale(k,k);c.translate(-540,-960);c.drawImage(plate,(index%2?-1:1)*exit*(j+1)*52,exit*(j+1)*-24,W,H);c.restore();}
    if(exit>.62){c.save();c.globalAlpha=(exit-.62)/.38*.88;box(c,0,0,W,H,'#fff');c.restore();}
   }
  }
  // Mid-film dark iris matches the reference's glowing silhouette reset.
  if(shot.paperTransition==='iris'&&local<.23){box(c,0,0,W,H,'#0b0c0e');subject(c,g,{scale:mix(.55,1,ease(local/.23))});}
  if(index>0&&local<.075){c.save();c.globalAlpha=.45*(1-local/.075);box(c,0,0,W,H,'#fff');c.restore();}
  window.snapshotState={index,actor:g.id,view:shot.view,local,paperLift:lift,paperAngle:angle,subjectScale:g.k,exit};
 }
 function overview(t,shot){
  const local=t-shot.start,next=states.find(s=>s.start>=shot.start+shot.duration&&s.function==='look'),main=next.actorIds[0],others=shot.actorIds.filter(id=>id!==main);
  const u=smooth((local-(shot.duration-.35))/.35),g=geometry(next,0),im=A[main+'-cutout'];
  box(c,0,0,W,H,pal.bg);
  if(u>0){c.save();c.globalAlpha=u;c.drawImage(scenePlate(next,0),0,0,W,H);cameraUI(c,next,0);c.restore()}
  for(let j=0;j<others.length;j++){
   const x=65+(j%2)*100,y=310+j*360,w=330,h=450;
   c.save();c.globalAlpha=(1-u)*ease((local-j*.1)/.35);c.translate(x+w/2,y+h/2);c.rotate(j%2?.07:-.065);box(c,-w/2-15,-h/2-15,w+30,h+40,pal.paper);imageCover(c,A[others[j]+'-photo'],-w/2,-h/2,w,h);c.restore();
  }
  c.save();c.globalAlpha=1-u;word(c,shot.title,70,125,68,pal.ink);c.restore();
  g.x+=mix(120,0,u);g.y=mix(215,g.y,u);subject(c,g,{alpha:ease(local/.4)});
 }
 function renderFrame(t){errors.length=0;t=clamp(t,0,P.duration-.00001);const index=states.findIndex(s=>t<s.start+s.duration),shot=states[index<0?states.length-1:index];
  c.save();c.setTransform(1,0,0,1,0,0);c.clearRect(0,0,W,H);
  if(shot.function==='overview')overview(t,shot);else renderShot(t,shot,index);
  OutfitCaptions.paint({P,c,shot,local:t-shot.start,errors,variant:'paper'});
  c.restore();window.renderErrors=[...errors];return{errors:[...errors],shot:shot.id,time:t};
 }
 async function boot(){await VideoFonts.load(P);await Promise.all(P.scenes.map(async s=>{const im=new Image;im.src=s.src;await im.decode();A['scene-'+s.id]=im}));
  await Promise.all(P.actors.map(async a=>{for(const key of ['photo','cutout']){const im=new Image;im.src=a[key];await im.decode();A[a.id+'-'+key]=im}
   const im=A[a.id+'-cutout'],pad=80,mask=document.createElement('canvas');mask.width=im.width+pad*2;mask.height=im.height+pad*2;const m=mask.getContext('2d');
   for(let j=0;j<16;j++){const angle=j*Math.PI/8;m.drawImage(im,pad+Math.cos(angle)*7,pad+Math.sin(angle)*7)}m.globalCompositeOperation='source-in';m.fillStyle='#fff';m.fillRect(0,0,mask.width,mask.height);
   const glow=document.createElement('canvas');glow.width=mask.width;glow.height=mask.height;const z=glow.getContext('2d');z.shadowColor='#fff';z.shadowBlur=28;z.drawImage(mask,0,0);A[a.id+'-glow']=glow;
  }));window.renderFrame=renderFrame;window.fontReport=window.videoFontReport;window.ready=true;renderFrame(0);
  let playing=false,pos=0,anchor=0;const seek=document.getElementById('seek');seek.max=P.duration;document.getElementById('toggle').onclick=()=>{if(pos>=P.duration)pos=0;playing=!playing;anchor=performance.now()-pos*1000};seek.oninput=e=>{playing=false;pos=+e.target.value;renderFrame(pos)};
  function tick(now){if(playing){pos=Math.min(P.duration,(now-anchor)/1000);renderFrame(pos);if(pos>=P.duration)playing=false}seek.value=pos;document.getElementById('toggle').textContent=playing?'暂停':'播放';document.getElementById('time').value=`${pos.toFixed(1)} / ${P.duration}s`;requestAnimationFrame(tick)}requestAnimationFrame(tick);
 }
 return{P,boot};
})();

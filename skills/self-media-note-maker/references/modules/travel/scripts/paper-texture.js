/* PaperTexture 1.0 — dependency-free, seeded Canvas 2D paper.
 * Script-tag API: PaperTexture.render(canvas, options); PaperTexture.toBlob(canvas).
 * Geometry is deterministic. Raster antialiasing may differ across browsers.
 */
(function (root) {
  'use strict';
  const defaults = Object.freeze({seed:20261105,width:1080,height:1528,folds:18,strength:0.8,grain:0.65,warmth:0.45});
  function rng(seed) {
    let state=seed>>>0;
    return () => {state=(state+0x6D2B79F5)>>>0;let t=state;t=Math.imul(t^(t>>>15),t|1);t^=t+Math.imul(t^(t>>>7),t|61);return ((t^(t>>>14))>>>0)/4294967296;};
  }
  function options(input) {
    const p={...defaults,...input};
    const ranges={seed:[0,4294967295],width:[128,4096],height:[128,4096],folds:[0,40],strength:[0,2],grain:[0,2],warmth:[0,1]};
    for(const [key,[lo,hi]] of Object.entries(ranges)) {
      if(!Number.isFinite(p[key])||p[key]<lo||p[key]>hi)throw new RangeError(`${key}: ${lo}..${hi}`);
    }
    for(const key of ['seed','width','height','folds'])if(!Number.isInteger(p[key]))throw new TypeError(`${key} must be an integer`);
    return p;
  }
  function makeCanvas(w,h) {
    const c=typeof OffscreenCanvas!=='undefined'?new OffscreenCanvas(w,h):document.createElement('canvas');
    c.width=w;c.height=h;return c;
  }
  function geometry(input) {
    const p=options(input),random=rng(p.seed^0xA4379E21),out=[];
    const between=(a,b)=>a+(b-a)*random();
    for(let i=0;i<p.folds;i++) {
      out.push({x:between(40,1040),y:between(25,1503),angle:between(0,Math.PI*2),
        length:i<4?between(650,1600):between(180,790),width:between(1.7,5.7),
        bend:between(-24,24),depth:between(0.045,0.11),phase:between(0,Math.PI*2),
        knots:Array.from({length:9},()=>between(-3.7,3.7))});
    }
    return out;
  }
  function surface(ctx,p) {
    const random=rng(p.seed^0x71BE385F),w=160,h=226,c=makeCanvas(w,h),cctx=c.getContext('2d');
    const pixels=cctx.createImageData(w,h),fields=[];
    for(const [gx,gy,weight] of [[5,7,3.4],[17,23,1.25],[53,73,0.45]]) {
      fields.push({gx,gy,weight,v:Float32Array.from({length:gx*gy},()=>random()*2-1)});
    }
    for(let y=0;y<h;y++)for(let x=0;x<w;x++) {
      let n=0;
      for(const f of fields) {
        const xx=x/(w-1)*(f.gx-1),yy=y/(h-1)*(f.gy-1),ix=Math.min(f.gx-2,Math.floor(xx)),iy=Math.min(f.gy-2,Math.floor(yy));
        let tx=xx-ix,ty=yy-iy;tx=tx*tx*(3-2*tx);ty=ty*ty*(3-2*ty);
        const a=f.v[iy*f.gx+ix]*(1-tx)+f.v[iy*f.gx+ix+1]*tx,b=f.v[(iy+1)*f.gx+ix]*(1-tx)+f.v[(iy+1)*f.gx+ix+1]*tx;
        n+=(a*(1-ty)+b*ty)*f.weight;
      }
      const edge=Math.min(x/(w-1),1-x/(w-1),y/(h-1),1-y/(h-1));
      n-=Math.exp(-edge*42)*1.3;
      const k=(y*w+x)*4;
      pixels.data[k]=226+n;pixels.data[k+1]=223-5*p.warmth+n;pixels.data[k+2]=217-16*p.warmth+n;pixels.data[k+3]=255;
    }
    cctx.putImageData(pixels,0,0);ctx.imageSmoothingEnabled=true;ctx.imageSmoothingQuality='high';ctx.drawImage(c,0,0,1080,1528);
  }
  function point(f,t) {
    const u=t*8,k=Math.min(7,Math.floor(u)),v=u-k,s=v*v*(3-2*v);
    const across=f.bend*Math.sin(Math.PI*t)+f.knots[k]*(1-s)+f.knots[k+1]*s;
    const along=(t-0.5)*f.length,ca=Math.cos(f.angle),sa=Math.sin(f.angle);
    return {x:f.x+along*ca-across*sa,y:f.y+along*sa+across*ca};
  }
  function creases(ctx,p,folds) {
    if(p.strength===0)return;
    // A fold is a short ribbon, shaded only across its width. No full-frame loop per fold.
    for(const f of folds) {
      const segments=Math.max(18,Math.ceil(f.length/24));
      for(let j=0;j<segments;j++) {
        const ta=j/segments,tb=(j+1)/segments,tm=(ta+tb)/2,a=point(f,ta),b=point(f,tb);
        const dx=b.x-a.x,dy=b.y-a.y,l=Math.hypot(dx,dy),nx=-dy/l,ny=dx/l;
        const taper=Math.pow(Math.sin(Math.PI*tm),0.65),width=f.width*(0.35+0.65*Math.sin(Math.PI*tm));
        const radius=width*7,depth=f.depth*p.strength*taper*(0.76+0.24*Math.sin(tm*11+f.phase)**2);
        const mx=(a.x+b.x)/2,my=(a.y+b.y)/2;
        const gradient=ctx.createLinearGradient(mx-nx*radius,my-ny*radius,mx+nx*radius,my+ny*radius);
        for(const [stop,color,alpha] of [[0,'56,47,36',0],[.21,'255,252,241',.10],[.40,'255,252,241',.55],[.455,'255,253,246',1.4],[.49,'255,253,246',.35],[.54,'47,40,32',.83],[.60,'55,47,36',.32],[.79,'55,47,36',.09],[1,'55,47,36',0]]) {
          gradient.addColorStop(stop,`rgba(${color},${Math.min(0.6,depth*alpha)})`);
        }
        ctx.fillStyle=gradient;
        // Small overlap avoids antialiasing pinholes along ribbon segments.
        const ex=dx/l*.12,ey=dy/l*.12;
        ctx.beginPath();ctx.moveTo(a.x-nx*radius-ex,a.y-ny*radius-ey);ctx.lineTo(b.x-nx*radius+ex,b.y-ny*radius+ey);
        ctx.lineTo(b.x+nx*radius+ex,b.y+ny*radius+ey);ctx.lineTo(a.x+nx*radius-ex,a.y+ny*radius-ey);ctx.closePath();ctx.fill();
      }
    }
  }
  function grain(ctx,p) {
    if(p.grain===0)return;
    const random=rng(p.seed^0xE935F8A7),w=384,h=384,c=makeCanvas(w,h),g=c.getContext('2d'),pixels=g.createImageData(w,h);
    for(let i=0;i<pixels.data.length;i+=4) {
      const n=(random()+random()+random()-1.5)*2,shade=n>0?255:0;
      pixels.data[i]=pixels.data[i+1]=pixels.data[i+2]=shade;
      pixels.data[i+3]=Math.round(Math.abs(n)*2.4*p.grain);
    }
    g.putImageData(pixels,0,0);
    ctx.save();ctx.resetTransform();ctx.fillStyle=ctx.createPattern(c,'repeat');ctx.fillRect(0,0,p.width,p.height);ctx.restore();
    const fibers=rng(p.seed^0x0D3F592B);
    ctx.lineWidth=.55;ctx.lineCap='round';
    for(let group=0;group<4;group++) {
      ctx.strokeStyle=group%2?`rgba(255,250,236,${0.04*p.grain})`:`rgba(70,60,45,${0.018*p.grain})`;
      ctx.beginPath();
      for(let i=0;i<850;i++) {
        const x=fibers()*1080,y=fibers()*1528,angle=fibers()*Math.PI*2,length=.6+fibers()*3.2;
        ctx.moveTo(x,y);ctx.lineTo(x+Math.cos(angle)*length,y+Math.sin(angle)*length);
      }
      ctx.stroke();
    }
  }
  function render(canvas,input={}) {
    const start=performance.now(),p=options(input);
    if(!canvas||typeof canvas.getContext!=='function')throw new TypeError('Pass a canvas');
    canvas.width=p.width;canvas.height=p.height;
    const ctx=canvas.getContext('2d',{alpha:false});
    if(!ctx)throw new Error('Canvas 2D is unavailable');
    ctx.setTransform(p.width/1080,0,0,p.height/1528,0,0);
    surface(ctx,p);const folds=geometry(p);creases(ctx,p,folds);grain(ctx,p);ctx.resetTransform();
    return {version:'canvas-paper-1.0',options:p,geometry:folds,drawMs:performance.now()-start};
  }
  function toBlob(canvas,type='image/png',quality) {
    if(typeof canvas.convertToBlob==='function')return canvas.convertToBlob({type,quality});
    return new Promise((resolve,reject)=>canvas.toBlob(blob=>blob?resolve(blob):reject(new Error('Image encoding failed')),type,quality));
  }
  root.PaperTexture=Object.freeze({version:'canvas-paper-1.0',defaults,render,geometry,toBlob});
})(globalThis);

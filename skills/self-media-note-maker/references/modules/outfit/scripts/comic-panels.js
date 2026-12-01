/* Shared procedural comic subdivision. No template catalogue or image generation. */
(function(root){
  'use strict';
  function rng(seed){let s=seed>>>0;return ()=>{s+=0x6D2B79F5;let t=s;t=Math.imul(t^(t>>>15),t|1);t^=t+Math.imul(t^(t>>>7),t|61);return ((t^(t>>>14))>>>0)/4294967296;};}
  function area(p){return Math.abs(p.reduce((s,a,i)=>{const b=p[(i+1)%p.length];return s+a[0]*b[1]-a[1]*b[0];},0))/2;}
  function bounds(p){const xs=p.map(v=>v[0]),ys=p.map(v=>v[1]);return [Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)];}
  function clip(p,n,d){
    const out=[];
    for(let i=0;i<p.length;i++){
      const a=p[i],b=p[(i+1)%p.length],da=a[0]*n[0]+a[1]*n[1]-d,db=b[0]*n[0]+b[1]*n[1]-d;
      if(da>=-1e-8)out.push(a);
      if((da>1e-8&&db< -1e-8)||(da< -1e-8&&db>1e-8)){const t=da/(da-db);out.push([a[0]+(b[0]-a[0])*t,a[1]+(b[1]-a[1])*t]);}
    }
    return out.filter((v,i)=>!i||Math.hypot(v[0]-out[i-1][0],v[1]-out[i-1][1])>1e-6);
  }
  function inset(p,amount){
    let result=p;
    for(let i=0;i<p.length&&result.length>=3;i++){
      const a=p[i],b=p[(i+1)%p.length],dx=b[0]-a[0],dy=b[1]-a[1];
      result=clip(result,[-dy,dx],-dy*a[0]+dx*a[1]+amount*Math.hypot(dx,dy));
    }
    return result;
  }
  function span(p,y){
    const xs=[];
    p.forEach((a,i)=>{const b=p[(i+1)%p.length];if(Math.min(a[1],b[1])<=y&&y<Math.max(a[1],b[1]))xs.push(a[0]+(b[0]-a[0])*(y-a[1])/(b[1]-a[1]));});
    return xs.length>=2?[Math.min(...xs),Math.max(...xs)]:null;
  }
  function safeBox(p,padding=14){
    const [,y0,,y1]=bounds(p),ys=Array.from({length:19},(_,i)=>y0+(y1-y0)*(i+1)/20);
    let best=null,score=-1;
    for(let i=0;i<ys.length;i++)for(let j=i+2;j<ys.length;j++){
      const top=ys[i],bottom=ys[j],cuts=[top,bottom,...p.filter(v=>v[1]>top&&v[1]<bottom).map(v=>v[1])];
      const spans=cuts.map(y=>span(p,y));if(spans.some(x=>!x))continue;
      const l=Math.max(...spans.map(x=>x[0]))+padding,r=Math.min(...spans.map(x=>x[1]))-padding;
      const w=r-l,h=bottom-top-2*padding,s=w*h;
      if(w>0&&h>0&&s>score){score=s;best=[l,top+padding,w,h];}
    }
    return best;
  }
  function signature(t){return t.axis?`${t.axis}${t.firstCount}(${signature(t.first)},${signature(t.second)})`:'P';}
  function generate(options={}){
    const {count,width=960,height=1080,density='short',ratios=null,gutter=12,acceptCell=null,weights=null,minSize=null,allowSmallRegion=false,rootAxis=null,rootFirstCount=null,minSlant=.04,maxSlant=.16}=options;
    if(!Number.isFinite(minSlant)||!Number.isFinite(maxSlant)||minSlant<0||maxSlant<minSlant||maxSlant>.45)throw Error('Slant range must be 0–0.45.');
    const seed=options.seed===undefined?crypto.getRandomValues(new Uint32Array(1))[0]:options.seed;
    if(!Number.isInteger(count)||count<1||count>9)throw Error('图片数量须为1—9；更多图片请分页。');
    if(!Number.isInteger(seed)||seed<0||seed>4294967295)throw Error('seed须为0—4294967295的整数。');
    if(!Number.isFinite(width)||!Number.isFinite(height)||width<(allowSmallRegion?240:600)||height<(allowSmallRegion?240:500))throw Error('内容区域太小，请扩大或分页。');
    if(!['short','narrative'].includes(density))throw Error('未知文案密度。');
    if(density==='narrative'&&count>4)throw Error('长旁白/台词每页最多4图，请分页。');
    if(!Number.isFinite(gutter)||gutter<8||gutter>32)throw Error('格间距须为8—32。');
    if(ratios!==null&&(!Array.isArray(ratios)||ratios.length!==count||ratios.some(v=>!Number.isFinite(v)||v<=0)))throw Error('图片比例须与图片数量一一对应。');
    if(rootAxis!==null&&!['H','V'].includes(rootAxis))throw Error('Invalid root split');
    if(rootFirstCount!==null&&(!Number.isInteger(rootFirstCount)||rootFirstCount<1||rootFirstCount>=count))throw Error('Invalid first panel group');
    if(acceptCell!==null&&typeof acceptCell!=='function')throw Error('acceptCell must be a function');
    if(weights!==null&&(!Array.isArray(weights)||weights.length!==count||weights.some(x=>!Number.isFinite(x)||x<=0)))throw Error('Invalid panel weights');
    if(minSize!==null&&(!Array.isArray(minSize)||minSize.length!==2||minSize.some(x=>!Number.isFinite(x)||x<=0)))throw Error('Invalid minimum content size');
    const random=rng(seed),scale=Math.min(width/960,height/1080),minW=(density==='narrative'?270:205)*scale,minH=(density==='narrative'?320:165)*scale;
    const average=width*height/count,base=[[0,0],[width,0],[width,height],[0,height]];
    let budget=0;
    function divide(poly,n,start,depth){
      if(++budget>900)return null;
      if(n===1){
        const points=inset(poly,gutter/2),box=points.length>=3?safeBox(points,14*scale):null;
        if(!box||box[2]<(minSize?.[0]??minW)||box[3]<(minSize?.[1]??minH)||area(poly)<average*.48)return null;
        if(acceptCell&&!acceptCell(box,start,points))return null;
        const aspect=box[2]/box[3];if(count>1&&(aspect<(acceptCell?.25:.34)||aspect>(density==='narrative'?3.3:4.8)))return null;
        return {cells:[{index:start+1,points,safeBox:box}],tree:{index:start+1}};
      }
      const [x0,y0,x1,y1]=bounds(poly),w=x1-x0,h=y1-y0,total=area(poly);
      for(let attempt=0;attempt<14;attempt++){
        const k=depth===0&&rootFirstCount!==null?rootFirstCount:1+Math.floor(random()*(n-1));
        // Geometry drives orientation; randomness keeps alternate structures viable.
        let verticalChance=Math.max(.2,Math.min(.8,w/(w+h)));
        if(ratios){const mean=ratios.slice(start,start+n).reduce((s,v)=>s+Math.log(v),0)/n;verticalChance+=mean<-.2?.13:mean>.25?-.12:0;}
        const axis=depth===0&&rootAxis?rootAxis:(random()<verticalChance?'V':'H');
        const slope=(random()<.5?-1:1)*(minSlant+random()*(maxSlant-minSlant));
        const normal=axis==='V'?[1,slope*w/h]:[slope*h/w,1];
        const projections=poly.map(v=>v[0]*normal[0]+v[1]*normal[1]);let lo=Math.min(...projections),hi=Math.max(...projections);
        const fraction=Math.max(.18,Math.min(.82,(weights?weights.slice(start,start+k).reduce((a,b)=>a+b,0)/weights.slice(start,start+n).reduce((a,b)=>a+b,0):k/n)+(random()-.5)*.18));
        for(let step=0;step<28;step++){const mid=(lo+hi)/2;const first=clip(poly,normal.map(v=>-v),-mid);if(area(first)/total<fraction)lo=mid;else hi=mid;}
        const d=(lo+hi)/2,first=clip(poly,normal.map(v=>-v),-d),second=clip(poly,normal,d);
        if(first.length<3||second.length<3||area(first)<average*.48*k||area(second)<average*.48*(n-k))continue;
        const left=divide(first,k,start,depth+1);if(!left)continue;
        const right=divide(second,n-k,start+k,depth+1);if(!right)continue;
        return {cells:[...left.cells,...right.cells],tree:{axis,firstCount:k,fraction,slope,first:left.tree,second:right.tree}};
      }
      return null;
    }
    let best=null,bestScore=Infinity;
    // Dense pages need more attempts with stronger slants. Keep the requested
    // count and safety constraints; never silently fall back to equal rectangles.
    for(let trial=0;trial<(acceptCell?36:ratios?30:32);trial++){
      budget=0;const candidate=divide(base,count,0,0);if(!candidate)continue;
      if(!ratios){best=candidate;break;}
      const score=candidate.cells.reduce((sum,c,i)=>sum+Math.abs(Math.log(c.safeBox[2]/c.safeBox[3]/ratios[i])),0);
      if(score<bestScore){best=candidate;bestScore=score;}
      if(trial>=6&&best)break;
    }
    if(!best)throw Error('当前尺寸和文案空间无法容纳这些图，请减少单页数量或扩大区域。');
    return {version:2,mode:'procedural',count,width,height,seed,density,gutter,ratios,weights,minSize,signature:signature(best.tree),tree:best.tree,cells:best.cells};
  }
  function svg(d,{guides=false}={}){
    let out=`<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${d.width} ${d.height}" role="img" aria-label="${d.count}格漫画分镜"><rect width="100%" height="100%" fill="#f4efe5"/>`;
    for(const c of d.cells){
      const pts=c.points.map(p=>p.join(',')).join(' '),[x,y,w,h]=c.safeBox;
      out+=`<polygon points="${pts}" fill="#fffdf8" stroke="#20251f" stroke-width="5" stroke-linejoin="round"/>`;
      if(guides)out+=`<rect x="${x}" y="${y}" width="${w}" height="${h}" fill="#dce5dc" fill-opacity=".55" stroke="#8d9f8c" stroke-dasharray="6 6"/>`;
      out+=`<text x="${x+w/2}" y="${y+h/2}" text-anchor="middle" dominant-baseline="middle" font-family="Arial,sans-serif" font-weight="900" font-style="italic" font-size="${Math.min(60,w*.21,h*.25)}" fill="#20251f">${String(c.index).padStart(2,'0')}</text>`;
    }
    return out+'</svg>';
  }
  root.ComicPanels={generate,svg};
  if(typeof module!=='undefined'&&module.exports)module.exports=root.ComicPanels;
})(typeof window==='undefined'?globalThis:window);

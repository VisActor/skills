/* A new movie has authored art direction, never a template-selected color theme. */
window.VideoAppearance=(()=>{
 const alpha=(hex,a)=>hex.slice(0,7)+Math.round(Math.max(0,Math.min(1,a))*255).toString(16).padStart(2,'0');
 function resolve(P){if(P.designMode!=='authored')return null;const v=P.visual;if(!v?.palette||!v.surface||!v.typography)throw Error('Authored art direction required');return v}
 function color(P,role,legacy,a=1){const v=resolve(P);return v?alpha(v.palette[role],a):legacy}
 function surface(T){const {P,c}=T,v=resolve(P);if(!v)return false;const p=v.palette;c.fillStyle=p.bg;c.fillRect(0,0,1080,1920);if(v.surface!=='flat'&&v.grainOpacity>0){c.save();c.fillStyle=alpha(p.ink,v.grainOpacity);for(let i=0;i<1800;i++)c.fillRect((i*137)%1080,(i*277)%1920,1+(i%3),1);if(v.surface==='paper'){c.strokeStyle=alpha(p.ink,v.grainOpacity*.3);for(let i=0;i<120;i++){c.beginPath();c.moveTo(0,(i*97)%1920);c.lineTo(1080,(i*97)%1920+8);c.stroke()}}c.restore()}return true}
 function decorations(T){const {P,c}=T,v=resolve(P);if(!v)return;for(const d of v.decorations||[]){const im=T.decorationImages?.[d.src];if(!im)continue;c.save();c.globalAlpha=d.opacity??1;c.translate(d.x+d.w/2,d.y+d.h/2);c.rotate(d.angle??0);c.drawImage(im,-d.w/2,-d.h/2,d.w,d.h);c.restore()}}
 async function loadDecorations(P){const out={};for(const d of P.visual?.decorations||[]){const im=new Image;im.src=d.src;await im.decode();out[d.src]=im}return out}
 return{alpha,resolve,color,surface,decorations,loadDecorations};
})();

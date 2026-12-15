/* Fonts belong to the work environment. Only this movie's resolved resources are loaded. */
window.VideoFonts=(()=>{
 let config,report=[];
 async function load(P){
  config=P.fontConfig;if(!config?.roles)throw Error('Missing work-environment font configuration');report=[];
  for(const [role,r] of Object.entries(config.roles)){
   const sources=config.mode==='system'?[{local:r.local||r.family,weight:r.weight,style:r.style}]:r.faces;
   if(!sources?.length)throw Error('No font resource for '+role);
   for(const f of sources){
    const src=f.local?'local('+JSON.stringify(f.local)+')':'url('+JSON.stringify(f.src)+')';
    const descriptors={weight:f.weight,style:f.style||'normal'};if(f.unicodeRange)descriptors.unicodeRange=f.unicodeRange;
    const face=new FontFace(r.alias,src,descriptors);
    try{await face.load();document.fonts.add(face)}catch(e){throw Error('Configured font unavailable: '+r.family+' ('+role+'). Repair the environment font config: '+e.message)}
   }
   await document.fonts.load(`${r.style} ${r.weight} 32px "${r.alias}"`,P.fontConfig.sample||'中文Aa0123');
   report.push({role,family:r.family,alias:r.alias,weight:r.weight,status:'loaded',source:config.mode});
  }
  await document.fonts.ready;window.videoFontReport=report;return report;
 }
 function family(role='body'){const r=config?.roles[role];if(!r)throw Error('Fonts must load before rendering');return '"'+r.alias+'",sans-serif'}
 function weight(role='body'){return config?.roles[role]?.weight||'400'}
 function font(size,role='body'){return `${config.roles[role].style} ${weight(role)} ${size}px ${family(role)}`}
 return{load,family,weight,font};
})();

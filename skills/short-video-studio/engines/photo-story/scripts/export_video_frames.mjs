// Accept an existing managed Page; never starts a separate browser.
import fs from 'node:fs/promises';
import path from 'node:path';
export async function exportFrames(page,project,{start=0,count,batch=10}={}){
 const movie=JSON.parse(await fs.readFile(path.join(project,'movie.json'),'utf8'));
 await page.waitForFunction(()=>window.ready);
 const fontCheck=await page.evaluate(()=>window.videoFontInspection);if(!fontCheck?.ready)throw Error('Inspect actual environment glyphs with inspectVideoFonts(page) before frame export');await fs.writeFile(path.join(project,'font-verification.json'),JSON.stringify(fontCheck,null,2));
 const total=Math.ceil(movie.duration*movie.fps-1e-7),end=Math.min(total,count===undefined?total:start+count);
 const dir=path.join(project,'frames');await fs.mkdir(dir,{recursive:true});
 for(let j=start;j<end;j+=batch){const stop=Math.min(end,j+batch);const frames=await page.evaluate(({j,stop,fps})=>{const out=[];for(let i=j;i<stop;i++){const r=window.renderFrame(i/fps);if(r.errors.length)throw Error(r.errors.join('\n'));out.push(document.querySelector('canvas').toDataURL('image/jpeg',.94).split(',')[1])}return out},{j,stop,fps:movie.fps});await Promise.all(frames.map((data,k)=>fs.writeFile(path.join(dir,String(j+k).padStart(5,'0')+'.jpg'),Buffer.from(data,'base64'))))}
 return {start,end,total,complete:start===0&&end===total};
}

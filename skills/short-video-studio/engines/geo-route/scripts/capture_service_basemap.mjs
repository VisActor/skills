// Existing managed Page on assets/video/basemap-capture.html; no browser launch or credential provisioning.
import fs from 'node:fs/promises';
export async function captureServiceBasemap(page,config,imagePath,metadataPath){
 if(!config.styleUrl||!config.libraryUrl||!config.attribution||!config.retrieved)throw Error('Map service configuration and attribution are required');
 await page.evaluate(c=>window.captureBasemap(c),config);await page.waitForFunction(()=>window.mapReady,undefined,{timeout:45000});
 const result=await page.evaluate(()=>{const m=window.providerMap,b=m.getBounds();return{bbox:[b.getWest(),b.getSouth(),b.getEast(),b.getNorth()],width:m.getCanvas().width,height:m.getCanvas().height,zoom:m.getZoom(),errors:window.mapErrors,png:m.getCanvas().toDataURL('image/png').split(',')[1]}});
 if(result.errors.length)throw Error('Map provider reported an error: '+result.errors.join('; '));
 await fs.writeFile(imagePath,Buffer.from(result.png,'base64'));delete result.png;
 Object.assign(result,{coordinate_system:'WGS84',url:config.sourceUrl||config.styleUrl,style:config.styleUrl,attribution:config.attribution,retrieved:config.retrieved});
 await fs.writeFile(metadataPath,JSON.stringify(result,null,2));return result;
}

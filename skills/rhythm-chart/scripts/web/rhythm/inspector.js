import {CAM_LABELS, TRACK_PALETTE, clock} from './shared.js';
export {clock};

const $=id=>document.getElementById(id);

const roles={drum:['普通拍','#d7f479'],downbeat:['重拍','#f5b272'],climax:['高潮转折','#c395f3']};
const turnColors={climax:'#c395f3',emotion:'#f48fb1',rhythm:'#79c0ff'};
const offbeat=['反拍','#a4aed0'];

function reportRow({at,title,detail},seek) {
  const li=document.createElement('li'), row=document.createElement('button');
  const time=document.createElement('span'), label=document.createElement('span'), cue=document.createElement('span');
  row.className='seek-row';
  row.title=[title,detail].filter(Boolean).join(' · ');
  time.className='mono';time.textContent=`${at.toFixed(3)} s`;
  label.className='entry-title';label.textContent=title;
  cue.className='detail';cue.textContent=detail??'';
  row.append(time,label,cue);
  row.type='button';
  row.addEventListener('click',()=>seek(at));
  li.append(row);
  return li;
}

function paginate(id,seek) {
  const panel=$(id), list=panel.querySelector('ol'), area=panel.querySelector('.page-body');
  const empty=panel.querySelector('.page-empty'), counter=panel.querySelector('output');
  const previous=panel.querySelector('[data-page=prev]'), next=panel.querySelector('[data-page=next]');
  let rows=[], offset=0, pageSize=1;
  function render() {
    if(!area.clientHeight)return;
    const rowHeight=parseFloat(getComputedStyle(panel).getPropertyValue('--row-height'));
    pageSize=Math.max(1,Math.floor(area.clientHeight/rowHeight));
    const count=Math.ceil(rows.length/pageSize);
    const page=Math.min(Math.max(0,count-1),Math.floor(offset/pageSize));
    offset=page*pageSize;
    list.replaceChildren(...rows.slice(offset,offset+pageSize).map(row=>reportRow(row,seek)));
    empty.hidden=rows.length>0;
    counter.textContent=count?`${page+1} / ${count} · ${rows.length} 条`:'0 条';
    previous.disabled=page===0;
    next.disabled=page+1>=count;
  }
  previous.addEventListener('click',()=>{offset-=pageSize;render();});
  next.addEventListener('click',()=>{offset+=pageSize;render();});
  new ResizeObserver(render).observe(area);
  return values=>{rows=values;offset=0;render();};
}

export function bindInspector(seek) {
  const showTrackPage=paginate('rhythm-paging',seek);
  const showShotPage=paginate('shot-paging',seek);
  const filter=$('rhythm-view');
  let rhythm=null, rhythmURL=null, subdivisions=new Set();

  const sbOverview=$('sb-overview'), sbCanvas=$('sb-attention'), sbActs=$('sb-acts');
  let sbReport=null;
  const trackPalette=TRACK_PALETTE.map(p=>p.wave);

  function drawActBar() {
    if(!sbReport||!sbCanvas)return;
    const {width,height}=sbCanvas.getBoundingClientRect();
    if(!width||!height)return;
    const dpr=window.devicePixelRatio||1;
    sbCanvas.width=width*dpr; sbCanvas.height=height*dpr;
    const ctx=sbCanvas.getContext('2d');
    ctx.scale(dpr,dpr);
    const dur=Math.max(1e-3, sbReport.length||1);
    const acts=sbReport.chapters||sbReport.acts||[];
    const trackColor=new Map();
    let ci=0;
    for(const act of acts) {
      if(!trackColor.has(act.track)) trackColor.set(act.track, trackPalette[ci++%trackPalette.length]);
      const x0=(act.t0/dur)*width, x1=(act.t1/dur)*width;
      const col=trackColor.get(act.track);
      ctx.fillStyle=col;
      ctx.globalAlpha=0.22;
      ctx.fillRect(x0,0,Math.max(1,x1-x0-1),height);
      ctx.globalAlpha=0.90;
      ctx.fillRect(x0,height-4,Math.max(1,x1-x0-1),4);
      ctx.fillStyle='#e8eef4'; ctx.globalAlpha=0.88; ctx.font='600 10px sans-serif';
      if(x1-x0>36) ctx.fillText(`第${act.index+1}章`, x0+5, 14);
      ctx.fillStyle=col; ctx.globalAlpha=0.85; ctx.font='500 9px monospace';
      if(x1-x0>48) ctx.fillText(String(act.track).slice(0,11), x0+5, 28);
    }
    for(const seam of sbReport.seams||[]) {
      const x=(seam.t/dur)*width;
      ctx.strokeStyle='#ffc94a'; ctx.globalAlpha=0.95; ctx.lineWidth=1.8;
      ctx.beginPath(); ctx.moveTo(x,0); ctx.lineTo(x,height); ctx.stroke();
    }
  }

  function showActsOverview(report) {
    sbReport=report;
    if(!sbOverview)return;
    const acts=report?.chapters||report?.acts||[];
    const active=acts.length>=2;
    sbOverview.hidden=!active;
    if(!active)return;
    if(sbActs) {
      sbActs.replaceChildren(...acts.map(a=>{
        const rangeTag = (a.srcTo > a.srcFrom) ? ` ${clock(a.srcFrom, 0)}–${clock(a.srcTo, 0)}` : '';
        return reportRow({
          at:a.t0,
          title:`第 ${a.index+1} 章 · ${a.title}`,
          detail:[`${a.fromDate} → ${a.toDate}`, CAM_LABELS[a.camera]||a.camera, `${a.track}${rangeTag}`].join(' · '),
        }, seek);
      }));
    }
    drawActBar();
  }

  if(sbCanvas) {
    sbCanvas.addEventListener('click',e=>{
      if(sbReport)seek(e.offsetX/sbCanvas.clientWidth*(sbReport.length||1));
    });
    new ResizeObserver(drawActBar).observe(sbCanvas);
  }

  function showShots(report) {
    $('shots-empty').hidden=Boolean(report);
    $('shots-content').hidden=!report;
    if(!report){showActsOverview(null);return;}
    showActsOverview(report);
    const {hits, combos, cards, mix, chapters, acts, seams}=report;
    const chList = chapters || acts || [];
    const periods=report.periodMode?'个观测期':'个交易日';
    $('date-range').textContent=`${report.from} — ${report.to} · ${report.sessions.toLocaleString()} ${periods}`;
    const uniqueTracks = new Set(chList.map(c=>c.track).filter(Boolean));
    const seamLabel = uniqueTracks.size <= 1 ? '次电影级切段' : '次电影级切歌';
    $('shot-caption').textContent=[
      chList.length>=2?`${chList.length} 章 · ${seams?.length||0} ${seamLabel}`:'',
      `命中 ${hits.length} 次`,`连击 ${combos} 组`,`事件卡 ${cards} 张`,
      mix?.target!=null?`混音目标 ${mix.target} LUFS`:'',
    ].filter(Boolean).join(' · ');
    showShotPage(hits.map(({at,date,kind,tier,label,sub})=>({
      at,
      title:`T${tier} · ${label}`,
      detail:[date,kind,sub].filter(Boolean).join(' · '),
    })));
  }

  function showRhythm(result) {
    rhythm=result;
    subdivisions=new Set(result?.subdivisions);
    $('tracks-empty').hidden=Boolean(result);
    $('tracks-content').hidden=!result;
    if(rhythmURL)URL.revokeObjectURL(rhythmURL);
    rhythmURL=null;
    $('rhythm-download').removeAttribute('href');
    if(!result)return;
    const separateAccents=Object.hasOwn(result.counts,'accent');
    const turns=result.turningPoints??[];
    const downbeatLabel=separateAccents?'小节首拍':'重拍';
    const stats=[['拍点',result.beats.length],[downbeatLabel,result.counts.downbeat]];
    if(turns.length)stats.push(['结构转折',turns.length]);
    if(separateAccents)stats.push(['响度重音',result.counts.accent]);
    if(subdivisions.size||!turns.length)stats.push(['反拍',subdivisions.size]);
    $('stats').replaceChildren(...stats.map(([name,count])=>{
      const item=document.createElement('div'), term=document.createElement('dt'), value=document.createElement('dd');
      term.textContent=name;value.textContent=count;
      item.append(term,value);
      return item;
    }));
    const sections=result.tempoSections??[];
    const tempos=sections.map(section=>section.bpm);
    const keyName=result.key?.name?` · ${result.key.name}`:'';
    $('beat-source').textContent=(result.bpm?`${result.bpm.toFixed(1)} BPM`:
      tempos.length?`${Math.min(...tempos).toFixed(1)}–${Math.max(...tempos).toFixed(1)} BPM`:'拍点时间轴')+keyName;
    $('audio-time').textContent=clock(result.duration);
    filter.value='all';
    filter.querySelector('[value=turns]').hidden=!turns.length;
    filter.querySelector('[value=downbeat]').textContent=downbeatLabel;
    filter.querySelector('[value=accent]').hidden=!separateAccents;
    filter.querySelector('[value=offbeat]').hidden=!subdivisions.size;
    showTracks();
    rhythmURL=URL.createObjectURL(new Blob([JSON.stringify(result,null,2)],{type:'application/json'}));
    $('rhythm-download').href=rhythmURL;
    drawRhythm();
  }

  function visibleBeats() {
    if(filter.value==='turns')return [];
    return rhythm.beats.filter(cue=>filter.value==='all'||
      (filter.value==='accent'?cue.accent:filter.value==='offbeat'?subdivisions.has(cue.at):cue.role===filter.value));
  }

  function beatLabel({at,role,accent,turn}) {
    if(subdivisions.has(at))return offbeat[0];
    const base=Object.hasOwn(rhythm.counts,'accent')&&role==='downbeat'
      ?(accent?'小节首拍 · 响度重音':'小节首拍')
      :(accent&&role==='drum'?'响度重音':roles[role][0]);
    if(turn){
      const tp=(rhythm.turningPoints??[]).find(item=>Math.abs(item.at-at)<0.05);
      if(tp?.label&&tp.label!==base)return `${base} · ${tp.label}`;
    }
    return base;
  }

  function showTracks() {
    if(!rhythm)return;
    if(filter.value==='turns'){
      showTrackPage((rhythm.turningPoints??[]).map(tp=>({
        at:tp.at,
        title:tp.label??tp.kind,
        detail:[tp.detail,tp.intensity!=null?`强度 ${Math.round(tp.intensity*100)}%`:''].filter(Boolean).join(' · '),
      })));
      return;
    }
    showTrackPage(visibleBeats().map(cue=>({
      at:cue.at,title:beatLabel(cue),
    })));
  }

  filter.addEventListener('change',()=>{
    showTracks();drawRhythm();
  });

  function drawRhythm() {
    if(!rhythm)return;
    const canvas=$('timeline'), {width,height}=canvas.getBoundingClientRect();
    if(!width||!height)return;
    const density=window.devicePixelRatio||1;
    canvas.width=width*density;canvas.height=height*density;
    const ctx=canvas.getContext('2d');
    ctx.scale(density,density);
    for(const cue of visibleBeats()) {
      const subdivision=subdivisions.has(cue.at);
      const loud=cue.accent&&cue.role==='drum';
      const size=(height-8)*(subdivision ? .12 : loud ? .50 : cue.role==='drum' ? .28 : .74);
      ctx.fillStyle=loud?'#8fcfda':(subdivision?offbeat:roles[cue.role])[1];
      const x=cue.at/rhythm.duration*width;
      ctx.fillRect(x,height-8-size,cue.role==='drum'?1:2,size);
    }
    if(filter.value==='all'||filter.value==='turns') {
      for(const tp of rhythm.turningPoints??[]) {
        const x=tp.at/rhythm.duration*width;
        const size=(height-8)*(tp.kind==='drop'?.96:.78);
        ctx.fillStyle=turnColors[tp.category]??'#c395f3';
        ctx.fillRect(x,height-8-size,tp.kind==='drop'?2.5:2,size);
      }
    }
  }

  $('timeline').addEventListener('click',e=>{
    if(rhythm)seek(e.offsetX/$('timeline').clientWidth*rhythm.duration);
  });
  new ResizeObserver(drawRhythm).observe($('timeline'));

  return {showRhythm,showShots};
}

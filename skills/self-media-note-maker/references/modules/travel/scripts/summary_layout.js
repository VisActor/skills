// Draw acquired weather values and measure supplied lists; never choose trip items.
() => {
  const pages=[...document.querySelectorAll('article[data-summary-layout="editorial-weather-v1"]')];
  const ns='http://www.w3.org/2000/svg';
  const make=(tag,attrs={},value) => {
    const el=document.createElementNS(ns,tag);
    for(const [key,val] of Object.entries(attrs))el.setAttribute(key,String(val));
    if(value!==undefined)el.textContent=String(value);
    return el;
  };
  const results=[];
  for(const [index,page] of pages.entries()) {
    if(page.querySelector('[data-placeholder]'))throw Error('总结页仍有示例槽；按本次行程填充物品与照片，手记先生成纸纹');
    const weather=page.querySelector('.tc-weather');
    const mode=weather?.dataset.weatherMode;
    if(!['forecast','climate','unset','demo'].includes(mode))throw Error('总结页需要天气状态：forecast、climate、unset，设计示意才用demo');
    const source=weather.querySelector('.tc-weather-source');
    if(mode==='forecast' && (!weather.dataset.weatherDates || !weather.dataset.source || !weather.dataset.checkedAt || !source?.textContent.trim()))
      throw Error('天气预报需适用日期、来源、查询时间，并在图上保留来源说明');
    if(mode==='climate' && (!weather.dataset.source || !source?.textContent.trim()))throw Error('季节参考需来源，注明非逐日预报');
    if(mode==='demo' && !/示意|示例/.test(source?.textContent||''))throw Error('设计天气必须在图上标注为示意或示例');
    const lists=['.tc-clothing-list','.tc-pack-list'].map(selector=>page.querySelector(selector));
    for(const list of lists) {
      if(!list || !list.children.length)throw Error('总结页分别填写本次衣物与必备物品清单，不复制默认物品');
      const entries=[...list.children].map(li=>li.textContent.trim());
      if(entries.some(value=>!value) || new Set(entries).size!==entries.length)throw Error('清单不能有空物品或重复条目');
      list.dataset.count=String(entries.length);
    }
    const maxCount=Math.max(...lists.map(list=>list.children.length));
    page.querySelector('.packing-lists').dataset.density=maxCount<=3?'sparse':'normal';
    const band=page.querySelector('.weather-band');
    band.dataset.hasPhoto=String(!!band.querySelector('.weather-photo img'));
    const plot=page.querySelector('.weather-plot');
    const readings=plot?[...plot.querySelectorAll('g.reading')]:[];
    if(readings.length && !['forecast','demo'].includes(mode))throw Error('日期未定或仅有季节资料时，不绘制逐小时预报曲线');
    if(plot && readings.length<2)throw Error('温度曲线需要至少两个真实采样点；没有逐小时资料就写天气说明');
    if(plot) {
      const data=readings.map(node=>{
        const label=node.dataset.hour?.trim();
        const temperature=Number(node.dataset.temperature);
        const icon=node.dataset.icon;
        const symbol=[...page.querySelectorAll('[data-weather-icon]')].find(s=>s.dataset.weatherIcon===icon);
        const match=/^(\d{1,2}):(\d{2})$/.exec(label||'');
        const clock=match?Number(match[1])*60+Number(match[2]):NaN;
        if(!match || Number(match[1])>23 || Number(match[2])>59 || !node.dataset.temperature?.trim() || !Number.isFinite(temperature) || !symbol)
          throw Error('天气点需要HH:MM、数值摄氏温度及母版支持的图标；不要估补缺项');
        return {node,label,temperature,symbol,clock};
      });
      let offset=0,previous=-1;
      for(const item of data) {
        if(item.clock+offset<previous && previous%1440-item.clock>720)offset+=1440;
        item.time=item.clock+offset;
        if(item.time<=previous)throw Error('天气采样须按实际时间先后排列，时间点不能重复');
        previous=item.time;
      }
      const values=data.map(item=>item.temperature);
      const rawRange=Math.max(...values)-Math.min(...values);
      const rough=Math.max(rawRange/3,1);
      const power=10**Math.floor(Math.log10(rough));
      const step=[1,2,5,10].map(n=>n*power).find(n=>n>=rough);
      let min=Math.floor(Math.min(...values)/step)*step;
      let max=Math.ceil(Math.max(...values)/step)*step;
      if(min===max){min-=step;max+=step;}
      const y=value=>220-(value-min)/(max-min)*130;
      const x=time=>88+(time-data[0].time)/(data.at(-1).time-data[0].time)*725;
      const points=data.map(item=>({x:x(item.time),y:y(item.temperature)}));
      let curve=`M${points[0].x} ${points[0].y}`;
      for(let i=1;i<points.length;i++) {
        const a=points[i-1],b=points[i],middle=(a.x+b.x)/2;
        curve+=` C${middle} ${a.y} ${middle} ${b.y} ${b.x} ${b.y}`;
      }
      plot.setAttribute('viewBox','0 0 900 305');
      plot.querySelectorAll('[data-summary-generated]').forEach(el=>el.remove());
      const drawing=make('g',{'data-summary-generated':'1'});
      const grid=make('g',{'class':'grid'});
      for(let value=min;value<=max+step*.01;value+=step) {
        grid.append(make('line',{x1:64,x2:854,y1:y(value),y2:y(value)}));
        grid.append(make('text',{x:35,y:y(value)+8},`${Number(value.toFixed(3))}°`));
      }
      drawing.append(grid);
      const fillId=`weather-area-${index}`;
      const defs=make('defs'),gradient=make('linearGradient',{id:fillId,x1:0,y1:0,x2:0,y2:1});
      gradient.append(make('stop',{'stop-color':'#7f9f82','stop-opacity':'.17'}),make('stop',{offset:1,'stop-color':'#7f9f82','stop-opacity':0}));
      defs.append(gradient);drawing.append(defs);
      drawing.append(make('path',{d:curve+` L${points.at(-1).x} 240 L${points[0].x} 240Z`,fill:`url(#${fillId})`}));
      drawing.append(make('path',{d:curve,'class':'temperature-line'}));
      plot.prepend(drawing);
      const minGap=Math.min(...points.slice(1).map((pt,i)=>pt.x-points[i].x));
      const iconSize=Math.min(58,minGap*.70);
      if(iconSize<30)throw Error('天气采样过密；按资料选择代表性时点或拆成多页，不挤小文字');
      data.forEach((item,i)=>{
        const pt=points[i];item.node.replaceChildren();
        item.node.append(make('title',{},`${item.label}，${item.temperature}摄氏度`));
        item.node.append(make('text',{'class':'value',x:pt.x,y:pt.y-43},`${item.temperature}°`));
        item.node.append(make('use',{href:'#'+item.symbol.id,x:pt.x-iconSize/2,y:pt.y-iconSize/2,width:iconSize,height:iconSize}));
        item.node.append(make('text',{'class':'hour',x:pt.x,y:278},item.label));
      });
    }
    for(const list of lists)for(const row of list.children) {
      const box=row.getBoundingClientRect();
      const label=row.querySelector('label')||row;
      const text=label.querySelector('.item-copy,b')||label;
      const content=text.getBoundingClientRect();
      if(content.height>box.height+1 || text.scrollWidth>text.clientWidth+1)
        throw Error('清单装不下；调整完整分组或续页，不能裁字、缩字或删除本次必需物品');
    }
    results.push({style:page.dataset.style,clothes:lists[0].children.length,essentials:lists[1].children.length,weatherMode:mode,weatherPoints:readings.length});
  }
  return results;
}

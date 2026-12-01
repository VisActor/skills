// Run during export. All coordinates and paths are frozen into the static HTML.
() => {
  for (const map of document.querySelectorAll('article.route .map')) {
    const article = map.closest('article');
    if (!article.querySelector('.route-background') && article.dataset.routeLayout !== 'alternating-v1') continue;
    const stops = [...map.querySelectorAll(':scope > .stop')];
    if (stops.length < 2) continue;
    const nodes = [...map.querySelectorAll(':scope > .node')];
    const legs = [...map.querySelectorAll(':scope > .leg')];
    const svg = map.querySelector(':scope > svg.paths');
    if (!svg || stops.length !== nodes.length || legs.length !== stops.length - 1)
      throw Error('路线页需为每站保留一个编号、每段保留一个交通标签和一层路径 SVG');
    const byKey = (list, key, value, index) =>
      list.find(el => el.dataset[key] === value) || list[index];
    const place = (element, left, top, transform) => {
      Object.assign(element.style, {position:'absolute', right:'auto', bottom:'auto',
        left:left+'%', top:top+'%', transform});
    };
    const width = map.clientWidth, height = map.clientHeight;
    if (!width || !height) throw Error('路线图区域没有可用宽高');
    const adaptive = article.dataset.routeLayout === 'alternating-v1';
    const cardWidth = adaptive ? 40 : 36;
    const rightEdge = 100 - cardWidth;
    if (adaptive) {
      const photoHeight = Math.round(Math.max(148, Math.min(300, height / stops.length * .48)));
      stops.forEach(stop => {const photo=stop.querySelector('.stop-photo');if(photo)photo.style.height=photoHeight+'px';});
    }
    const pad = 2;
    const points = stops.map((stop, i) => {
      const right = i % 2 === 1;
      stop.style.width = cardWidth+'%';
      const half = stop.getBoundingClientRect().height / height * 50;
      const y = Math.max(half + pad, Math.min(100 - half - pad, (i+.5)*100/stops.length));
      place(stop, right ? rightEdge : 0, y, 'translateY(-50%)');
      const key = stop.dataset.stop || String(i+1);
      const x = right ? rightEdge-4 : cardWidth+4;
      place(byKey(nodes,'node',key,i), x, y, 'translate(-50%,-50%)');
      return {x, y, edge:right ? rightEdge : cardWidth, key};
    });
    // Preserve SVG titles/defs; every segment shares its endpoints with the numbered stops.
    svg.setAttribute('viewBox','0 0 1000 1000');
    svg.setAttribute('preserveAspectRatio','none');
    svg.querySelectorAll('path.route-line, path.leader, :scope > path').forEach(el => el.remove());
    const path = (cls, d, from, to) => {
      const p = document.createElementNS('http://www.w3.org/2000/svg','path');
      p.setAttribute('class',cls); p.setAttribute('d',d);
      if (from) Object.assign(p.dataset,{from,to});
      svg.appendChild(p);
    };
    points.forEach((pt,i) => {
      path('leader', 'M'+pt.x*10+' '+pt.y*10+' H'+pt.edge*10);
      if (!i) return;
      const prev = points[i-1], mid = (pt.y+prev.y)/2;
      path('route-line', 'M'+prev.x*10+' '+prev.y*10+' V'+mid*10+' H'+pt.x*10+' V'+pt.y*10,prev.key,pt.key);
      place(byKey(legs,'from',prev.key,i-1), 50, mid, 'translate(-50%,-50%)');
    });
    const boxes = [...stops, ...legs].map(el => el.getBoundingClientRect());
    const collision = boxes.some((a,i) => boxes.slice(i+1).some(b =>
      Math.min(a.right,b.right)-Math.max(a.left,b.left)>2 && Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>2));
    if (collision || points.some((pt,i) => i && pt.y<=points[i-1].y))
      throw Error('路线卡片或交通标签相叠，请将行程续页并保留站间交通');
  }
}

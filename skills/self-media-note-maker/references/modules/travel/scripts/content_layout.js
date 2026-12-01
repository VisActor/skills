// Layout only: preserve manuscript text and asset bindings. Freeze results on export.
() => {
  const pages = [...document.querySelectorAll('article.travel-page[data-layout-version="2"],article[data-summary-layout="editorial-weather-v1"]')];
  const errors = [];
  const routeFamilies = new Map();
  for (const page of pages) {
    page.querySelectorAll('[data-template-decoration]').forEach(el => el.remove());
    const role = page.dataset.function;
    if (role === 'detail') {
      for (const block of ['positioning','highlights','story'])
        if (!page.querySelector(`[data-role="${block}"]`)?.textContent.trim())
          errors.push('景点详情缺少定位、打卡拍照或文化故事；缺资料先查证，不编造');
      const gallery = page.querySelector('.tc-photo-grid');
      if (gallery) {
        const photos = [...gallery.children];
        if (!photos.length || photos.length > 4) errors.push('详情页保留 1–4 张实际照片，多图请续页');
        gallery.dataset.count = String(photos.length);
        const first = gallery.querySelector('img');
        const ratio = first?.naturalHeight ? first.naturalWidth / first.naturalHeight : 1;
        gallery.dataset.flow = ratio >= 1.25 ? 'wide' : 'portrait';
      }
    }
    if (role === 'comparison') {
      const options = [...page.querySelectorAll('.tc-options > figure')];
      if (options.length < 2 || options.length > 3) errors.push('对比页容纳 2–3 个对象；更多对象分组对比，沿用共同维度');
      page.style.setProperty('--tc-options', options.length);
      page.dataset.optionCount = String(options.length);
      const rows = [...page.querySelectorAll('.tc-comparison-table tr')];
      if (!rows.length) errors.push('对比页需要共同维度');
      for (const row of rows)
        if (row.querySelectorAll('td').length !== options.length || !row.querySelector('th[scope="row"]'))
          errors.push('对比页每个维度必须对应每个对象，缺项写待核实，不错位填入');
    }
    if (role === 'summary' && !page.dataset.summaryLayout) {
      const weather = page.querySelector('.tc-weather');
      const mode = weather?.dataset.weatherMode;
      if (!['forecast','climate','unset'].includes(mode)) errors.push('天气需标明 forecast、climate 或 unset');
      if (mode === 'forecast' && (!weather.dataset.weatherDates || !weather.dataset.source || !weather.dataset.checkedAt))
        errors.push('逐日预报需要适用日期、来源和查询时间');
      if (mode === 'forecast' && !weather.querySelector('.tc-weather-source')?.textContent.trim())
        errors.push('逐日预报在图上保留日期、来源与查询时间');
      if (mode === 'climate' && (!weather.dataset.source || !weather.querySelector('.tc-weather-source')?.textContent.trim()))
        errors.push('季节参考需要来源，并在图上说明不是逐日预报');
      if (!page.querySelector('.tc-dressing')?.textContent.trim()) errors.push('行前总结缺少穿搭提醒');
      const list = page.querySelector('.tc-pack-list');
      const count = list?.children.length || 0;
      if (!count) errors.push('行前总结缺少必备物品清单');
      if (list) {list.dataset.count = String(count);list.dataset.sparse = String(count < 5);}
      const days = page.querySelector('.tc-weather-days');
      if (days) days.style.setProperty('--weather-days', String(days.children.length));
    }
    if (role === 'route' && page.dataset.routeKind !== 'geographic') {
      const family = page.dataset.routeLayout;
      if (family !== 'alternating-v1' || !page.matches('.route') || !page.querySelector('.map'))
        errors.push('顺序路线页使用统一的 alternating-v1 母版，不能中途换成列表或时间轴');
      const key = page.dataset.style || 'magazine';
      if (routeFamilies.has(key) && routeFamilies.get(key) !== family) errors.push('同篇路线页的模板不一致');
      routeFamilies.set(key, family);
      const count = page.querySelectorAll('.map > .stop').length;
      if (count < 2 || count > 4) errors.push('每张路线放 2–4 站；更多站连续续页，保留跨页的交通衔接');
    }
  }
  if (pages.length) {
    // Once a note opts into the new contract, every schematic route follows it.
    for (const page of document.querySelectorAll('article[data-function="route"],article.route')) {
      if (page.dataset.routeKind === 'geographic' || page.matches('.geographic-route,[data-page="paper-map"]')) continue;
      if (page.dataset.layoutVersion !== '2' || page.dataset.routeLayout !== 'alternating-v1')
        errors.push('同篇包含旧式顺序路线页；请统一到已选路线母版，保留原稿与站序');
    }
  }
  if (errors.length) throw Error([...new Set(errors)].join('；'));
  return {pages:pages.length,routeFamilies:Object.fromEntries(routeFamilies)};
}

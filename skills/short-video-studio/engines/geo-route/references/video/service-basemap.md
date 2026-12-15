# 地图服务底图

先使用当前宿主已有地图API或可访问的开放地图服务，取简洁、北向上的道路/水系/公园底图。不用自己画的粗线重构基础地理，也不把照片叠在路线和文字上。地图负责路线，照片放地图外的统一相框区；图上只留必要站名、编号、交通用时和来源。

无现成密钥时可选 [OpenFreeMap](https://openfreemap.org/) 的公开服务，数据来自OSM、无需注册或密钥；它支持MapLibre及自定义图层。[当前官方指南](https://openfreemap.org/quick_start/)允许隐藏POI、建筑和标签等图层。服务条款和可用性先按当前环境核对；有凭证要求的服务不能换旧域名绕过。

## 截图与坐标

通过已有受管Page打开本包 `assets/video/basemap-capture.html`，读 `scripts/capture_service_basemap.mjs`。提供当前可用的MapLibre脚本URL、服务styleUrl、目标bbox、画幅、日期与署名后调用captureServiceBasemap，得到PNG及精确视窗metadata。可用的例子为MapLibre 5.6.1的公开分发脚本，以及 `https://tiles.openfreemap.org/styles/positron`；不是要求每篇都用同一供应商/配色。可在config.sourceLayers与excludeLayerPattern明确哪些不影响本路线理解的图层要隐藏。

配置示例：`{libraryUrl,styleUrl,sourceUrl,bbox:[west,south,east,north],width:972,height:1000,padding:80,attribution,retrieved}`。保存的是地图完全加载/idle后的真实canvas；图层缺失、瓦片错误、空白或水印不得当作成品。截图保留API的真实方位，不用标记画面位置反推地理点。一个模板用竖图、另一个用横图时分别截取，不能拉伸同一张图。

每个地图数据对象加 `basemap:{asset,bbox,coordinate_system:"WGS84",width,height,url,attribution,retrieved}`；asset须存在于本篇assets，bbox来自地图API实际getBounds，不是最初的fitBounds输入。其余stops/legs仍采用原有有来源WGS84协议。`route`要求每条路线有服务截图，缺失就补资料，不静默退回旧粗线底图。

## 成片绘制

`route`把服务视窗投影到图片像素，按同一Mercator坐标绘路线、节点、站名及leg.annotation。保持图片原比例；字幕/照片不盖地图。未来路段可细虚线、已行路段细实线，水系/道路本身使用服务地图的正常线宽。标签避让站点和彼此，移得较远时加引线明确归属。

OpenFreeMap用于视频需保留 `© OpenMapTiles · © OpenStreetMap contributors`；可以额外写OpenFreeMap。实际服务、样式、日期、图片和视窗随工程保存，成片离线播放不再请求地图服务。地图清晰不等于实地即时导航，交通估算仍保持原来的范围说明。

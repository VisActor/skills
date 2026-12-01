# 有来源的地理地图

地图模板负责呈现已有地理资料，不替用户确认导航路径。优先使用用户提供、许可允许的地图与坐标，或从地图提供方取得数据。保持提供方署名；不同坐标系不得直接混画，特别不能把 WGS84 与 GCJ-02／BD-09 当作一致。

## 本地 SVG 工具

`scripts/geo_map.py` 无第三方依赖、无网络访问，接受有来源的 WGS84 底图几何和点位，按同一 Web Mercator 投影输出北向上的可编辑 SVG。保持纵横比例，不以装饰布局挪动真实点位。

```bash
python scripts/geo_map.py --input /绝对路径/map-data.json --output /绝对路径/map.svg
```

输出必须是新文件，脚本拒绝覆盖已有目标，也防止处理期间的竞争写入。重跑用 `map-v2.svg` 等新路径，比较后再更新模板引用；输入或坐标不合法时会说明原因并停止，不替换旧地图。

输入对象：

| 字段 | 约定 |
| --- | --- |
| `bbox` | `[west,south,east,north]`，WGS84十进制度；经度在前；南北纬限制±85°，不跨180°经线 |
| `source` | `name`、HTTP(S) `url`、可见 `attribution`、`retrieved` 必填；建议附 `license`、原始数据URL |
| `features` | 非空GeoJSON Feature数组，仅支持 LineString / Polygon（含内环）；不是完整GIS解析器 |
| `features[].properties.kind` | `green`、`water`、`building`、`road`、`path`、`boundary`；决定表现层，不改地理关系 |
| `stops` | 1–8个点，唯一非空字符串`id`、`label`、`coordinates:[lon,lat]`、坐标依据`source`必填 |
| `order` | 顺序数组，必须正好覆盖所有点一次；省略时按stops顺序 |

所有坐标必须在bbox内，Polygon环须闭合。不合法输入明确拒绝；底图超出范围应先按真实边界裁剪或扩大bbox，不能把越界点硬拉进框内。脚本不自动抓取、猜坐标或转换其他坐标系。MultiPolygon等可规范化拆为多个Polygon，不丢弃内环。

SVG内只生成编号点和虚线顺序连接，点名留给模板右侧图例。源数据道路、建筑和绿地可作地理参照；顺序虚线与底图道路是不同含义。1点不生成连接，n点生成n−1段。模板默认右栏3点，脚本最大8点不代表该布局能直接容纳8张照片。

将生成的SVG内联替换 `data-slot="geographic-map"`，移除该槽的占位标记，保留SVG的diagram标记、来源、可见版权署名。在图下写数据日期、点位代表中心还是入口以及连接线含义。不能给示意路线补一个指北针就当作地理地图。

## 来源与许可

来源字段是记录要求，不自动证明事实。人工核对点名、地理方位、坐标出处和图例；区域中心只能作为标记位置，不能暗示入口。自OpenStreetMap提取的数据遵循其[版权与署名要求](https://www.openstreetmap.org/copyright)，保留 `© OpenStreetMap contributors`，必要时交付所用衍生数据及许可。其他提供方按其自身条款处理，不用OSM署名替代其他底图的要求。

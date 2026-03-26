const nodeImageMap = {
  "中国丝绸博物馆": "/node-images/中国丝绸博物馆.jpg",
  "中山公园": "/node-images/中山公园.jpg",
  "九溪十八涧": "/node-images/jiuxi.jpg",
  "九溪烟树": "/node-images/九溪烟树.jpg",
  "京杭大运河": "/node-images/京杭大运河.jpg",
  "六和塔": "/node-images/六和塔.jpg",
  "南宋御街": "/node-images/nansongyujie.jpg",
  "吴山夜市": "/node-images/吴山夜市.jpg",
  "吴山广场": "/node-images/吴山广场.jpg",
  "宋城景区": "/node-images/宋城景区.jpg",
  "岳王庙": "/node-images/yuewangmiao.jpg",
  "断桥残雪": "/node-images/断桥残雪.jpg",
  "武林广场": "/node-images/武林广场.jpg",
  "河坊街": "/node-images/河坊街.jpg",
  "法喜寺": "/node-images/faxisi.jpg",
  "清河坊古街": "/node-images/清河坊古街.jpg",
  "湘湖景区": "/node-images/湘湖景区.jpg",
  "灵隐寺": "/node-images/灵隐寺.jpg",
  "胡雪岩故居": "/node-images/胡雪岩故居.jpg",
  "良渚博物院": "/node-images/liangzhu.jpg",
  "西湖": "/node-images/西湖.jpg",
  "西溪湿地": "/node-images/西溪湿地.jpg",
  "雷峰塔": "/node-images/雷峰塔.jpg",
  "飞来峰": "/node-images/feilaifeng.jpg",
  "龙井村": "/node-images/longjingcun.jpg",
  "龙井茶园": "/node-images/龙井茶园.png",
};

function normalizeLookupKey(value) {
  return String(value || "")
    .trim()
    .toLowerCase()
    .replace(/\s+/g, "")
    .replace(/[·•\-—_]/g, "");
}

const normalizedNodeImageMap = new Map(
  Object.entries(nodeImageMap).map(([key, value]) => [normalizeLookupKey(key), value])
);

export function resolveMappedNodeImage(node) {
  if (!node) return "";

  for (const candidate of [node.id, node.name]) {
    const mapped = normalizedNodeImageMap.get(normalizeLookupKey(candidate));
    if (mapped) {
      return mapped;
    }
  }

  return "";
}

export default nodeImageMap;

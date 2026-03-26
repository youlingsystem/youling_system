export const QUICK_PROMPTS = [
  "想去杭州体验茶文化，安排 2 天轻松一点的路线",
  "帮我规划 1 天杭州经典路线，适合第一次来",
  "我想在杭州安排 2 天亲子游，强度不要太高",
  "帮我设计一条雨天也能玩的杭州文化路线"
];

export const PAGE_LINKS = [
  {
    title: "行程总览",
    path: "/unified",
    legacyPath: "/unified_legacy",
    desc: "适合第一次整体规划时使用，对话、地图和景点关系会放在同一页。"
  },
  {
    title: "对话助手",
    path: "/chat",
    legacyPath: "/chat_legacy",
    desc: "更适合先把需求聊明白，再一点点调整路线。"
  },
  {
    title: "路线地图",
    path: "/rag",
    legacyPath: "/rag_legacy",
    desc: "更适合直接生成路线，边看地图边确认动线。"
  },
  {
    title: "游记整理",
    path: "/travel_note",
    legacyPath: "",
    desc: "把这次路线、对话和途中建议整理成可编辑的游记草稿。"
  },
  {
    title: "知识图谱",
    path: "/knowledge_graph",
    legacyPath: "/knowledge_graph_legacy",
    desc: "更适合从景点之间的联系来理解这条路线。"
  },
  {
    title: "景点关系",
    path: "/graph",
    legacyPath: "/graph_legacy",
    desc: "不需要先规划路线，也能直接浏览景点之间的关系。"
  }
];

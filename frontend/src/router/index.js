import { createRouter, createWebHistory } from "vue-router";
import HomeView from "@/views/HomeView.vue";
import UnifiedView from "@/views/UnifiedView.vue";
import ChatView from "@/views/ChatView.vue";
import RagView from "@/views/RagView.vue";
import KnowledgeGraphView from "@/views/KnowledgeGraphView.vue";
import GraphView from "@/views/GraphView.vue";
import TravelNoteView from "@/views/TravelNoteView.vue";

// 这里的路由基路径来自服务端模板注入，和 Vite 的静态资源 base 不是同一概念。
const routerBase =
  typeof window !== "undefined" && window.__YOULING_ROUTER_BASE__
    ? window.__YOULING_ROUTER_BASE__
    : "/";

const routes = [
  {
    path: "/",
    name: "home",
    component: HomeView,
    meta: { title: "首页" }
  },
  {
    path: "/unified",
    name: "unified",
    component: UnifiedView,
    meta: { title: "行程总览" }
  },
  {
    path: "/chat",
    name: "chat",
    component: ChatView,
    meta: { title: "智能对话" }
  },
  {
    path: "/rag",
    name: "rag",
    component: RagView,
    meta: { title: "路线地图" }
  },
  {
    path: "/knowledge_graph",
    name: "knowledge-graph",
    component: KnowledgeGraphView,
    meta: { title: "知识图谱" }
  },
  {
    path: "/graph",
    name: "graph",
    component: GraphView,
    meta: { title: "景点关系" }
  },
  {
    path: "/travel_note",
    name: "travel-note",
    component: TravelNoteView,
    meta: { title: "游记整理" }
  }
];

const router = createRouter({
  history: createWebHistory(routerBase),
  routes,
  scrollBehavior() {
    return { top: 0 };
  }
});

router.afterEach((to) => {
  document.title = to.meta?.title ? `${to.meta.title} · 智游灵` : "智游灵";
});

export default router;

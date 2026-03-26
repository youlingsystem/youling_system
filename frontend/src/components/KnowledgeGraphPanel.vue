<script setup>
import * as d3 from "d3";
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue";
import { resolveMappedNodeImage } from "@/data/nodeImageMap";

const props = defineProps({
  graphData: {
    type: Object,
    default: () => ({ nodes: [], links: [], categories: [] })
  },
  routes: {
    type: Array,
    default: () => []
  },
  focusNodeName: {
    type: String,
    default: ""
  }
});

const containerRef = ref(null);
const searchTerm = ref("");
const routeOnly = ref(false);
const repulsion = ref(220);
const linkDistance = ref(120);
const layoutMode = ref("force");
const activeCategories = ref([]);
const selectedNodeId = ref(null);
const selectedNodeImageFailed = ref(false);

let svg;
let tooltip;
let simulation;
let rootGroup;
let linkSelection;
let nodeSelection;
let labelSelection;
let zoomBehavior;
let currentZoomTransform = d3.zoomIdentity;
let knownCategoryNames = new Set();
let categoriesInitialized = false;
let nodePositionCache = new Map();

const routeNodeIds = computed(() => {
  const ids = new Set();
  props.routes.forEach((dayRoute) => {
    (dayRoute || []).forEach((poi) => ids.add(String(poi.id)));
  });
  return ids;
});

const normalizedData = computed(() => {
  const categories = Array.isArray(props.graphData?.categories)
    ? props.graphData.categories.map((category) => ({
        name: category.name,
        color: category.color || "#60a5fa"
      }))
    : [];

  const categoryColorMap = new Map(categories.map((item) => [item.name, item.color]));

  const nodes = Array.isArray(props.graphData?.nodes)
    ? props.graphData.nodes.map((node) => {
        const category = node.category || node.category_type || "未分类";
        const properties = node.properties || {};

        return {
          ...node,
          id: String(node.id),
          name: node.name || "未命名景点",
          category,
          color: node.color || categoryColorMap.get(category) || "#60a5fa",
          rating: typeof node.rating === "number" ? node.rating : null,
          reviews: node.reviews ?? null,
          popularity: node.popularity ?? null,
          description: node.description || "暂无描述",
          ticketPrice: node.ticket_price ?? properties.price ?? "待补充",
          visitTime: node.visit_time ?? properties.visit_time ?? "待补充",
          address: node.address || "",
          openingHours: node.opening_hours || "",
          bestSeason: node.best_season || "",
          historicalSignificance: node.historical_significance || "",
          transportation: node.transportation || "",
          tips: node.tips || "",
          imageUrl: node.imageUrl || node.image_url || "",
          image: node.image || "",
          inRoute: Boolean(node.highlighted) || routeNodeIds.value.has(String(node.id))
        };
      })
    : [];

  const nodeIdSet = new Set(nodes.map((node) => node.id));
  const links = Array.isArray(props.graphData?.links)
    ? props.graphData.links
        .map((link, index) => {
          const sourceId = String(typeof link.source === "object" ? link.source.id : link.source);
          const targetId = String(typeof link.target === "object" ? link.target.id : link.target);
          return {
            id: `${sourceId}-${targetId}-${index}`,
            sourceId,
            targetId,
            type: link.type || "related"
          };
        })
        .filter((link) => nodeIdSet.has(link.sourceId) && nodeIdSet.has(link.targetId))
    : [];

  return { nodes, links, categories };
});

const visibleCategories = computed(() =>
  normalizedData.value.categories.length
    ? normalizedData.value.categories
    : Array.from(new Set(normalizedData.value.nodes.map((node) => node.category))).map((name) => ({
        name,
        color: normalizedData.value.nodes.find((node) => node.category === name)?.color || "#60a5fa"
      }))
);

const visibleNodes = computed(() => {
  const enabledCategories = new Set(activeCategories.value);
  return normalizedData.value.nodes.filter((node) => {
    const categoryVisible = categoriesInitialized ? enabledCategories.has(node.category) : true;
    const routeVisible = routeOnly.value ? node.inRoute : true;
    return categoryVisible && routeVisible;
  });
});

const visibleLinks = computed(() => {
  const nodeIds = new Set(visibleNodes.value.map((node) => node.id));
  return normalizedData.value.links.filter(
    (link) => nodeIds.has(link.sourceId) && nodeIds.has(link.targetId)
  );
});

const selectedNode = computed(
  () => visibleNodes.value.find((node) => node.id === selectedNodeId.value) || null
);

function normalizeAssetPath(path) {
  const raw = String(path || "").trim();
  if (!raw) return "";
  if (/^(?:https?:)?\/\//.test(raw) || raw.startsWith("data:")) {
    return raw;
  }

  const base = String(import.meta.env.BASE_URL || "/").replace(/\/?$/, "/");
  const clean = raw.replace(/^\/+/, "");
  return `${base}${clean}`;
}

function resolveNodeImage(node) {
  if (!node) return "";
  return normalizeAssetPath(node.imageUrl || node.image || resolveMappedNodeImage(node) || "");
}

const selectedNodeImageSrc = computed(() => resolveNodeImage(selectedNode.value));

const connectedNodes = computed(() => {
  if (!selectedNode.value) return [];

  const ids = new Set();
  visibleLinks.value.forEach((link) => {
    if (link.sourceId === selectedNode.value.id) {
      ids.add(link.targetId);
    } else if (link.targetId === selectedNode.value.id) {
      ids.add(link.sourceId);
    }
  });

  return Array.from(ids)
    .map((id) => visibleNodes.value.find((node) => node.id === id))
    .filter(Boolean)
    .slice(0, 10);
});

const graphStats = computed(() => ({
  nodes: visibleNodes.value.length,
  links: visibleLinks.value.length,
  routes: visibleNodes.value.filter((node) => node.inRoute).length
}));

function destroyGraph() {
  if (simulation) {
    nodePositionCache = new Map(
      simulation.nodes().map((node) => [
        String(node.id),
        {
          x: node.x,
          y: node.y
        }
      ])
    );
  }
  if (simulation) {
    simulation.stop();
    simulation = null;
  }
  if (svg) {
    svg.remove();
    svg = null;
  }
  if (tooltip) {
    tooltip.remove();
    tooltip = null;
  }
  linkSelection = null;
  nodeSelection = null;
  labelSelection = null;
  rootGroup = null;
  zoomBehavior = null;
}

function getNodeRadius(node) {
  const base = node.inRoute ? 9 : 7;
  const scoreBoost = node.rating ? Math.min(node.rating * 0.8, 4) : 0;
  return Math.min(base + scoreBoost, 14);
}

function renderTooltipContent(node) {
  if (!tooltip) return;

  tooltip.html("");
  tooltip.append("div").attr("class", "text-base font-semibold").text(node.name);
  tooltip.append("div").attr("class", "mt-1 text-xs text-slate-300").text(node.category);

  if (node.rating) {
    tooltip
      .append("div")
      .attr("class", "mt-2 text-xs text-amber-300")
      .text(`${"★".repeat(Math.round(node.rating))} ${node.rating}`);
  }

  tooltip
    .append("div")
    .attr("class", "mt-3 text-xs leading-6 text-slate-200")
    .text(String(node.description || "").slice(0, 120));
}

function focusNode(node) {
  if (!node) return;
  selectedNodeId.value = node.id;
}

function focusNodeByName(name) {
  const keyword = String(name || "").trim().toLowerCase();
  if (!keyword) return;

  const exactMatch =
    visibleNodes.value.find((node) => node.name.toLowerCase() === keyword) ||
    normalizedData.value.nodes.find((node) => node.name.toLowerCase() === keyword);

  const fuzzyMatch =
    visibleNodes.value.find((node) => node.name.toLowerCase().includes(keyword)) ||
    normalizedData.value.nodes.find((node) => node.name.toLowerCase().includes(keyword));

  const target = exactMatch || fuzzyMatch;
  if (!target) return;

  selectedNodeId.value = target.id;
}

function resetFilters() {
  activeCategories.value = visibleCategories.value.map((item) => item.name);
  routeOnly.value = false;
  searchTerm.value = "";
}

function getGraphDimensions() {
  return {
    width: containerRef.value?.clientWidth || 880,
    height: containerRef.value?.clientHeight || 620
  };
}

function updateNodeVisualState() {
  if (!nodeSelection || !labelSelection) return;

  const keyword = searchTerm.value.trim().toLowerCase();

  nodeSelection
    .each((d) => {
      d.matched = keyword ? d.name.toLowerCase().includes(keyword) : false;
    })
    .attr("stroke", (d) =>
      d.id === selectedNodeId.value
        ? "#ffffff"
        : d.matched
          ? "#f8fafc"
          : d.inRoute
            ? "rgba(255,255,255,0.85)"
            : "rgba(255,255,255,0.45)"
    )
    .attr("stroke-width", (d) => (d.id === selectedNodeId.value ? 3 : d.matched || d.inRoute ? 2.2 : 1.4))
    .style(
      "filter",
      (d) =>
        d.id === selectedNodeId.value || d.matched || d.inRoute
          ? "drop-shadow(0 0 10px rgba(56,189,248,0.45))"
          : "none"
    );

  labelSelection
    .attr("fill", (d) =>
      d.id === selectedNodeId.value || d.matched ? "rgba(255,255,255,0.98)" : "rgba(255,255,255,0.85)"
    )
    .attr("font-weight", (d) => (d.id === selectedNodeId.value || d.matched ? 700 : 400));
}

function applySimulationLayout() {
  if (!simulation) return;

  const { width, height } = getGraphDimensions();
  const linkForce = simulation.force("link");

  simulation.force("charge", d3.forceManyBody().strength(-repulsion.value));
  if (linkForce && typeof linkForce.distance === "function") {
    linkForce.distance(linkDistance.value);
  }

  if (layoutMode.value === "cluster") {
    const categoryPositions = new Map(
      visibleCategories.value.map((category, index) => [
        category.name,
        {
          x: ((index % 2) + 1) * (width / 3),
          y: (Math.floor(index / 2) + 1) * (height / (Math.max(Math.ceil(visibleCategories.value.length / 2), 1) + 1))
        }
      ])
    );

    simulation
      .force(
        "x",
        d3
          .forceX((d) => categoryPositions.get(d.category)?.x ?? width / 2)
          .strength(0.28)
      )
      .force(
        "y",
        d3
          .forceY((d) => categoryPositions.get(d.category)?.y ?? height / 2)
          .strength(0.28)
      )
      .force("radial", null);
  } else if (layoutMode.value === "radial") {
    simulation
      .force("x", null)
      .force("y", null)
      .force("radial", d3.forceRadial(Math.min(width, height) * 0.34, width / 2, height / 2).strength(0.85));
  } else {
    simulation
      .force("x", d3.forceX(width / 2).strength(0.08))
      .force("y", d3.forceY(height / 2).strength(0.08))
      .force("radial", null);
  }

  simulation.alpha(0.8).restart();
}

function renderGraph() {
  destroyGraph();

  if (!containerRef.value) return;
  containerRef.value.innerHTML = "";
  if (!visibleNodes.value.length) {
    containerRef.value.innerHTML =
      '<div class="flex h-full items-center justify-center px-6 text-center text-sm text-slate-400">当前筛选条件下没有节点，请恢复分类筛选或先生成路线。</div>';
    return;
  }

  const { width, height } = getGraphDimensions();

  const nodes = visibleNodes.value.map((node) => ({
    ...node,
    matched: searchTerm.value
      ? node.name.toLowerCase().includes(searchTerm.value.trim().toLowerCase())
      : false,
    x: nodePositionCache.get(node.id)?.x,
    y: nodePositionCache.get(node.id)?.y
  }));

  const links = visibleLinks.value.map((link) => ({
    ...link,
    source: link.sourceId,
    target: link.targetId
  }));

  svg = d3
    .select(containerRef.value)
    .append("svg")
    .attr("width", width)
    .attr("height", height)
    .attr("class", "h-full w-full");

  tooltip = d3
    .select(containerRef.value)
    .append("div")
    .attr(
      "class",
      "pointer-events-none absolute z-20 max-w-xs rounded-2xl border border-white/20 bg-slate-950/92 px-4 py-3 text-sm text-white opacity-0 shadow-2xl transition"
    );

  rootGroup = svg.append("g");

  zoomBehavior = d3
    .zoom()
    .scaleExtent([0.6, 2.2])
    .on("zoom", (event) => {
      currentZoomTransform = event.transform;
      rootGroup.attr("transform", event.transform);
    });

  svg.call(zoomBehavior);
  svg.call(zoomBehavior.transform, currentZoomTransform);

  linkSelection = rootGroup
    .append("g")
    .attr("stroke", "rgba(255,255,255,0.16)")
    .attr("stroke-width", 1.4)
    .selectAll("line")
    .data(links)
    .join("line");

  nodeSelection = rootGroup
    .append("g")
    .selectAll("circle")
    .data(nodes)
    .join("circle")
    .attr("r", (d) => getNodeRadius(d))
    .attr("fill", (d) => d.color)
    .call(
      d3
        .drag()
        .on("start", (event) => {
          if (!event.active) simulation.alphaTarget(0.3).restart();
          event.subject.fx = event.subject.x;
          event.subject.fy = event.subject.y;
        })
        .on("drag", (event) => {
          event.subject.fx = event.x;
          event.subject.fy = event.y;
        })
        .on("end", (event) => {
          if (!event.active) simulation.alphaTarget(0);
          event.subject.fx = null;
          event.subject.fy = null;
        })
    )
    .on("click", (event, d) => {
      event.stopPropagation();
      focusNode(d);
    })
    .on("mouseenter", function (event, d) {
      renderTooltipContent(d);
      tooltip.style("opacity", 1);
      d3.select(this).attr("r", getNodeRadius(d) + 2);
    })
    .on("mousemove", (event) => {
      tooltip.style("left", `${event.offsetX + 18}px`).style("top", `${event.offsetY + 18}px`);
    })
    .on("mouseleave", function (event, d) {
      tooltip.style("opacity", 0);
      d3.select(this).attr("r", getNodeRadius(d));
    });

  labelSelection = rootGroup
    .append("g")
    .selectAll("text")
    .data(nodes)
    .join("text")
    .text((d) => (d.name.length > 8 ? `${d.name.slice(0, 8)}…` : d.name))
    .attr("font-size", 10)
    .attr("fill", "rgba(255,255,255,0.85)")
    .attr("text-anchor", "middle")
    .attr("dy", -12);

  simulation = d3
    .forceSimulation(nodes)
    .force(
      "link",
      d3
        .forceLink(links)
        .id((d) => d.id)
        .distance(linkDistance.value)
    )
    .force("charge", d3.forceManyBody().strength(-repulsion.value))
    .force("center", d3.forceCenter(width / 2, height / 2))
    .force("collision", d3.forceCollide().radius((d) => getNodeRadius(d) + 12));

  applySimulationLayout();

  simulation.on("tick", () => {
    linkSelection
      .attr("x1", (d) => d.source.x)
      .attr("y1", (d) => d.source.y)
      .attr("x2", (d) => d.target.x)
      .attr("y2", (d) => d.target.y);

    nodeSelection.attr("cx", (d) => d.x).attr("cy", (d) => d.y);
    labelSelection.attr("x", (d) => d.x).attr("y", (d) => d.y);
  });

  updateNodeVisualState();
}

function toggleCategory(categoryName) {
  if (activeCategories.value.includes(categoryName)) {
    activeCategories.value = activeCategories.value.filter((item) => item !== categoryName);
  } else {
    activeCategories.value = [...activeCategories.value, categoryName];
  }
}

function starText(score) {
  if (!score) return "暂无评分";
  const full = Math.round(score);
  return `${"★".repeat(full)}${"☆".repeat(5 - full)} ${score}`;
}

watch(
  visibleCategories,
  (categories) => {
    const nextNames = categories.map((category) => category.name);

    if (!categoriesInitialized) {
      activeCategories.value = nextNames;
      knownCategoryNames = new Set(nextNames);
      categoriesInitialized = true;
      return;
    }

    const currentSelection = new Set(activeCategories.value);
    const nextSelection = nextNames.filter(
      (name) => currentSelection.has(name) || !knownCategoryNames.has(name)
    );

    knownCategoryNames = new Set(nextNames);
    if (currentSelection.size === 0) {
      activeCategories.value = [];
      return;
    }

    activeCategories.value = nextSelection.length ? nextSelection : nextNames;
  },
  { immediate: true }
);

watch(
  visibleNodes,
  (nodes) => {
    if (!nodes.length) {
      selectedNodeId.value = null;
      return;
    }

    if (!nodes.some((node) => node.id === selectedNodeId.value)) {
      selectedNodeId.value = nodes.find((node) => node.inRoute)?.id || nodes[0].id;
    }
  },
  { immediate: true }
);

watch(
  () => [props.graphData, props.routes, routeOnly.value, activeCategories.value.join("|")],
  () => {
    renderGraph();
  },
  { deep: true }
);

watch(searchTerm, (value) => {
  const keyword = value.trim().toLowerCase();
  if (keyword) {
    const match = visibleNodes.value.find((node) => node.name.toLowerCase().includes(keyword));
    if (match) {
      selectedNodeId.value = match.id;
    }
  }
  updateNodeVisualState();
});

watch(selectedNodeId, () => {
  selectedNodeImageFailed.value = false;
  updateNodeVisualState();
});

watch(selectedNodeImageSrc, () => {
  selectedNodeImageFailed.value = false;
});

function handleSelectedNodeImageError() {
  selectedNodeImageFailed.value = true;
}

watch(
  () => props.focusNodeName,
  (name) => {
    if (!name) return;
    focusNodeByName(name);
  },
  { immediate: true }
);

watch([repulsion, linkDistance, layoutMode], () => {
  applySimulationLayout();
});

onMounted(renderGraph);
onBeforeUnmount(destroyGraph);
</script>

<template>
  <section class="glass-panel overflow-hidden">
    <div class="flex items-center justify-between border-b border-slate-200/70 px-6 py-5">
      <div>
        <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">景点关系</p>
        <h2 class="mt-1 text-lg font-semibold text-slate-900">旅游知识图谱</h2>
      </div>
      <div class="flex flex-wrap items-center gap-2">
        <span class="rounded-full border border-slate-200 bg-white/80 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-500">
          {{ graphStats.nodes }} 个节点
        </span>
        <span class="rounded-full border border-cyan-100 bg-cyan-50 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-cyan-700">
          {{ graphStats.routes }} 个高亮点
        </span>
      </div>
    </div>

    <div class="grid gap-5 px-6 py-5 2xl:grid-cols-[280px_minmax(0,1fr)_320px]">
      <aside class="space-y-5">
        <article class="rounded-[26px] border border-white/70 bg-white/85 p-5">
          <p class="text-sm font-semibold text-slate-900">图谱筛选</p>
          <label class="mt-4 block">
            <span class="mb-2 block text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">搜索节点</span>
            <input
              v-model="searchTerm"
              type="text"
              class="w-full rounded-2xl border border-slate-200 bg-slate-50/80 px-4 py-3 text-sm outline-none transition focus:border-blue-300 focus:bg-white"
              placeholder="输入景点名称"
            />
          </label>

          <div class="mt-4 flex flex-wrap gap-2">
            <button
              type="button"
              class="rounded-full px-4 py-2 text-sm font-medium transition"
              :class="routeOnly ? 'bg-slate-900 text-white' : 'border border-slate-200 bg-white text-slate-600'"
              @click="routeOnly = !routeOnly"
            >
              仅看当前路线
            </button>
            <button
              type="button"
              class="rounded-full border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-600 transition hover:text-blue-700"
              @click="resetFilters"
            >
              重置筛选
            </button>
          </div>

          <div class="mt-5">
            <p class="text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">景点分类</p>
            <div class="mt-3 flex flex-wrap gap-2">
              <button
                v-for="category in visibleCategories"
                :key="category.name"
                type="button"
                class="inline-flex items-center gap-2 rounded-full border px-3 py-2 text-sm transition"
                :class="
                  activeCategories.includes(category.name)
                    ? 'border-transparent bg-slate-900 text-white'
                    : 'border-slate-200 bg-white text-slate-600'
                "
                @click="toggleCategory(category.name)"
              >
                <span class="h-2.5 w-2.5 rounded-full" :style="{ backgroundColor: category.color }"></span>
                {{ category.name }}
              </button>
            </div>
          </div>
        </article>

        <article class="rounded-[26px] border border-white/70 bg-white/85 p-5">
          <p class="text-sm font-semibold text-slate-900">布局参数</p>

          <label class="mt-4 block">
            <span class="mb-2 block text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">布局模式</span>
            <select
              v-model="layoutMode"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none transition focus:border-blue-300"
            >
              <option value="force">自由力导向</option>
              <option value="cluster">分类聚类</option>
              <option value="radial">辐射布局</option>
            </select>
          </label>

          <label class="mt-5 block">
            <span class="mb-2 flex items-center justify-between text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">
              <span>节点排斥力</span>
              <span>{{ repulsion }}</span>
            </span>
            <input v-model="repulsion" type="range" min="80" max="420" step="10" class="w-full" />
          </label>

          <label class="mt-5 block">
            <span class="mb-2 flex items-center justify-between text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">
              <span>连接距离</span>
              <span>{{ linkDistance }}</span>
            </span>
            <input v-model="linkDistance" type="range" min="70" max="220" step="5" class="w-full" />
          </label>

          <div class="mt-5 rounded-2xl border border-cyan-100 bg-cyan-50/80 px-4 py-3 text-sm leading-7 text-cyan-800">
            当前高亮节点表示已经进入推荐路线。你可以拖动节点、缩放画面，点击节点查看详情；切换筛选时图谱会按当前条件更新。
          </div>
        </article>
      </aside>

      <div class="relative h-[700px] overflow-hidden rounded-[30px] bg-gradient-to-b from-ink-950 to-ink-900">
        <div ref="containerRef" class="h-full w-full"></div>
      </div>

      <aside class="space-y-5">
        <article class="rounded-[26px] border border-white/70 bg-white/85 p-5">
          <p class="text-sm font-semibold text-slate-900">节点详情</p>

          <div v-if="selectedNode" class="mt-4 space-y-4">
            <div
              class="flex h-40 items-center justify-center overflow-hidden rounded-[24px] bg-slate-100 text-sm text-slate-400"
            >
              <img
                v-if="selectedNodeImageSrc && !selectedNodeImageFailed"
                :src="selectedNodeImageSrc"
                :alt="selectedNode.name"
                class="h-full w-full object-cover"
                loading="lazy"
                @error="handleSelectedNodeImageError"
              />
              <div v-else class="flex flex-col items-center gap-2 px-4 text-center">
                <span class="text-2xl">🖼️</span>
                <span class="font-medium text-slate-500">暂无图片</span>
                <span class="text-xs leading-6 text-slate-400">可在 frontend/public/node-images/ 中补充该节点图片</span>
              </div>
            </div>

            <div>
              <div class="flex items-start justify-between gap-3">
                <div>
                  <h3 class="text-xl font-semibold text-slate-900">{{ selectedNode.name }}</h3>
                  <p class="mt-1 text-sm text-slate-500">{{ selectedNode.category }}</p>
                </div>
                <span
                  class="rounded-full px-3 py-1 text-xs font-semibold"
                  :style="{ backgroundColor: `${selectedNode.color}20`, color: selectedNode.color }"
                >
                  {{ selectedNode.inRoute ? "路线中" : "图谱节点" }}
                </span>
              </div>

              <div class="mt-3 text-sm leading-7 text-slate-600">{{ selectedNode.description }}</div>
            </div>

            <div class="grid gap-3 sm:grid-cols-2">
              <div class="rounded-2xl border border-slate-200 bg-slate-50/85 px-4 py-3">
                <p class="text-xs uppercase tracking-[0.22em] text-slate-400">评分</p>
                <p class="mt-2 text-sm font-semibold text-slate-900">{{ starText(selectedNode.rating) }}</p>
              </div>
              <div class="rounded-2xl border border-slate-200 bg-slate-50/85 px-4 py-3">
                <p class="text-xs uppercase tracking-[0.22em] text-slate-400">游览时长</p>
                <p class="mt-2 text-sm font-semibold text-slate-900">{{ selectedNode.visitTime }}</p>
              </div>
              <div class="rounded-2xl border border-slate-200 bg-slate-50/85 px-4 py-3">
                <p class="text-xs uppercase tracking-[0.22em] text-slate-400">票价信息</p>
                <p class="mt-2 text-sm font-semibold text-slate-900">{{ selectedNode.ticketPrice }}</p>
              </div>
              <div class="rounded-2xl border border-slate-200 bg-slate-50/85 px-4 py-3">
                <p class="text-xs uppercase tracking-[0.22em] text-slate-400">热度</p>
                <p class="mt-2 text-sm font-semibold text-slate-900">{{ selectedNode.popularity || "待补充" }}</p>
              </div>
            </div>

            <div v-if="selectedNode.address || selectedNode.openingHours || selectedNode.bestSeason" class="space-y-3">
              <div v-if="selectedNode.address" class="rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600">
                <strong class="mr-2 text-slate-900">地址</strong>{{ selectedNode.address }}
              </div>
              <div v-if="selectedNode.openingHours" class="rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600">
                <strong class="mr-2 text-slate-900">开放时间</strong>{{ selectedNode.openingHours }}
              </div>
              <div v-if="selectedNode.bestSeason" class="rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm text-slate-600">
                <strong class="mr-2 text-slate-900">最佳季节</strong>{{ selectedNode.bestSeason }}
              </div>
            </div>

            <div v-if="selectedNode.historicalSignificance || selectedNode.transportation || selectedNode.tips" class="space-y-3">
              <div
                v-if="selectedNode.historicalSignificance"
                class="rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm leading-7 text-slate-600"
              >
                <strong class="mr-2 text-slate-900">历史意义</strong>{{ selectedNode.historicalSignificance }}
              </div>
              <div
                v-if="selectedNode.transportation"
                class="rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm leading-7 text-slate-600"
              >
                <strong class="mr-2 text-slate-900">交通建议</strong>{{ selectedNode.transportation }}
              </div>
              <div
                v-if="selectedNode.tips"
                class="rounded-2xl border border-cyan-100 bg-cyan-50/80 px-4 py-3 text-sm leading-7 text-cyan-800"
              >
                <strong class="mr-2 text-cyan-900">游览贴士</strong>{{ selectedNode.tips }}
              </div>
            </div>
          </div>

          <div v-else class="mt-4 rounded-[24px] border border-dashed border-slate-200 bg-white/65 px-5 py-8 text-sm leading-7 text-slate-500">
            点击左侧图谱中的任意节点，这里会显示更完整的景点信息。
          </div>
        </article>

        <article class="rounded-[26px] border border-white/70 bg-white/85 p-5">
          <div class="flex items-center justify-between gap-3">
            <p class="text-sm font-semibold text-slate-900">相关节点</p>
            <span class="rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-semibold text-slate-500">
              {{ connectedNodes.length }}
            </span>
          </div>

          <div v-if="connectedNodes.length" class="mt-4 space-y-3">
            <button
              v-for="node in connectedNodes"
              :key="node.id"
              type="button"
              class="w-full rounded-2xl border border-slate-200 bg-slate-50/80 px-4 py-3 text-left transition hover:border-blue-200 hover:bg-white"
              @click="focusNode(node)"
            >
              <div class="flex items-center justify-between gap-3">
                <span class="font-semibold text-slate-900">{{ node.name }}</span>
                <span
                  class="rounded-full px-2 py-1 text-[11px] font-semibold"
                  :style="{ backgroundColor: `${node.color}20`, color: node.color }"
                >
                  {{ node.category }}
                </span>
              </div>
              <p class="mt-2 text-sm leading-6 text-slate-600">{{ node.description.slice(0, 72) }}</p>
            </button>
          </div>

          <div v-else class="mt-4 rounded-2xl border border-dashed border-slate-200 bg-white/65 px-4 py-5 text-sm text-slate-500">
            当前节点没有可展示的连接关系。
          </div>
        </article>
      </aside>
    </div>
  </section>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import L from "leaflet";
import RealtimeSuggestionCard from "@/components/RealtimeSuggestionCard.vue";
import {
  fetchDestinationCompanion,
  fetchRealtimeTripSuggestion,
  fetchRealtimeWeather
} from "@/lib/api";
import {
  buildRealtimeTripContext,
  buildSuggestionContextSummary
} from "@/lib/realtimeTrip";

const props = defineProps({
  routes: {
    type: Array,
    default: () => []
  },
  loading: {
    type: Boolean,
    default: false
  }
});

const emit = defineEmits(["agent-question", "context-change"]);

const SATELLITE_TILE_URL =
  "https://webst01.is.autonavi.com/appmaptile?style=6&x={x}&y={y}&z={z}";
const VECTOR_TILE_URL =
  "https://webrd01.is.autonavi.com/appmaptile?lang=zh_cn&size=1&scale=1&style=8&x={x}&y={y}&z={z}";

const DESTINATION_EXTRAS = [
  {
    keys: ["灵隐", "lingyin"],
    stayDuration: "建议停留 2 至 3 小时",
    pitfalls: [
      "不要一进门就被边角小点位分散精力，先把主轴和代表性区域看完。",
      "如果飞来峰一带人流很密，先看主体空间，再补细节和拍照。"
    ],
    foods: [
      { title: "寺前素面", desc: "清淡但补给效率高，适合逛完主轴后恢复体力。", rating: "4.6", lat: 30.2428, lng: 120.1015 },
      { title: "山林茶席", desc: "适合放慢节奏，接着聊历史和建筑细节。", rating: "4.7", lat: 30.2444, lng: 120.1036 }
    ],
    photos: [
      { title: "飞来峰石刻位", desc: "适合把山体纹理和佛像放进同一画面。", bestTime: "上午柔光", lat: 30.2441, lng: 120.1024 },
      { title: "山门纵深位", desc: "拍建筑中轴和人流关系，层次更完整。", bestTime: "下午偏晚", lat: 30.2433, lng: 120.1018 }
    ]
  },
  {
    keys: ["西湖", "望山桥", "卖鱼桥"],
    stayDuration: "建议停留 1.5 至 2 小时",
    pitfalls: [
      "不要只停在桥上拍一张就走，西湖这种点位更适合前后多走几个视角。",
      "高峰时段桥面会拥挤，先拍景再拍人像更省时间。"
    ],
    foods: [
      { title: "湖畔杭帮菜", desc: "适合第一站或收尾时补充经典杭州风味。", rating: "4.5", lat: 30.2598, lng: 120.1488 },
      { title: "湖边茶点", desc: "轻量停留，不打断慢游节奏。", rating: "4.6", lat: 30.2609, lng: 120.1506 }
    ],
    photos: [
      { title: "桥面逆光位", desc: "适合拍水面反光和桥梁结构。", bestTime: "日落前后", lat: 30.2618, lng: 120.1499 },
      { title: "湖岸留白位", desc: "天气好时很适合做人物氛围照。", bestTime: "清晨或傍晚", lat: 30.2602, lng: 120.1519 }
    ]
  },
  {
    keys: ["龙井", "茶", "longjing"],
    stayDuration: "建议停留 2 小时左右",
    pitfalls: [
      "茶园坡道较多，别把所有点位一口气走满，留些体力给体验和休息。",
      "如果天气闷热，优先把暴晒点位留到后面或缩短停留。"
    ],
    foods: [
      { title: "茶园农家菜", desc: "适合体验龙井虾仁、笋干等本地口味。", rating: "4.7", lat: 30.2168, lng: 120.1135 },
      { title: "村口茶咖", desc: "适合休息和继续聊采茶、制茶体验。", rating: "4.6", lat: 30.2183, lng: 120.1147 }
    ],
    photos: [
      { title: "茶垄斜坡位", desc: "适合拍层层递进的茶园纹理。", bestTime: "上午或雨后", lat: 30.2174, lng: 120.1127 },
      { title: "村口高点位", desc: "离场前回望整体茶园景观最出片。", bestTime: "傍晚柔光", lat: 30.2191, lng: 120.1158 }
    ]
  }
];

const mapElement = ref(null);
const mapViewportRef = ref(null);
const mode = ref("satellite");
const currentPosition = ref(null);
const lastPosition = ref(null);
const currentAccuracy = ref(null);
const lastUpdatedAt = ref("");
const locationMode = ref("idle");
const locateError = ref("");
const weather = ref(null);
const weatherLoading = ref(false);
const currentStopIndex = ref(0);
const suggestionQuestion = ref("");
const destinationQuestion = ref("");
const suggestionCollapsed = ref(false);
const suggestionVisible = ref(false);
const suggestionLoading = ref(false);
const realtimeSuggestion = ref(null);
const activeDestination = ref(null);
const destinationLoading = ref(false);
const destinationTab = ref("route");
const destinationVoice = ref("gentle");
const narrationPlaying = ref(false);
const destinationPayload = ref(null);
const destinationWeatherText = ref("天气同步中");
const previewMode = ref(false);
const clockNow = ref(Date.now());

let mapInstance;
let baseLayer;
let routeLayer;
let userLayer;
let destinationPoiLayer;
const geolocationWatchId = ref(null);
let clockTimer = null;
let mapResizeObserver = null;
let arrivalStopId = null;
let lastSuggestionStopId = null;
let suggestionRequestId = 0;
let suggestionAbortController = null;
let destinationRequestId = 0;
let destinationAbortController = null;
let suppressFollowPause = false;
let suppressFollowPauseTimer = null;
let lastWeatherSyncAt = 0;
let lastWeatherPosition = null;

function toFiniteCoordinate(value) {
  if (value === null || value === undefined || value === "") {
    return null;
  }

  const numeric = typeof value === "string" ? Number(value.trim()) : Number(value);
  return Number.isFinite(numeric) ? numeric : null;
}

function hasValidCoordinates(lat, lng) {
  return (
    Number.isFinite(lat) &&
    Number.isFinite(lng) &&
    lat >= -90 &&
    lat <= 90 &&
    lng >= -180 &&
    lng <= 180
  );
}

function normalizeStop(poi, dayIndex, stopIndex) {
  const latitude = toFiniteCoordinate(poi?.latitude ?? poi?.lat);
  const longitude = toFiniteCoordinate(poi?.longitude ?? poi?.lng ?? poi?.lon);
  const validCoordinates = hasValidCoordinates(latitude, longitude);

  return {
    ...poi,
    dayIndex,
    stopIndex,
    latitude: validCoordinates ? latitude : null,
    longitude: validCoordinates ? longitude : null,
    hasValidCoordinates: validCoordinates
  };
}

const normalizedStops = computed(() =>
  props.routes.flatMap((dayRoute, dayIndex) =>
    (dayRoute || []).map((poi, stopIndex) => normalizeStop(poi, dayIndex, stopIndex))
  )
);

const flattenedStops = computed(() =>
  normalizedStops.value.filter((stop) => stop.hasValidCoordinates)
);

const invalidStopCount = computed(
  () => Math.max(normalizedStops.value.length - flattenedStops.value.length, 0)
);

const currentStop = computed(() => flattenedStops.value[currentStopIndex.value] || null);
const nextStopLabel = computed(() => currentStop.value?.name || "未开始");
const realtimeTripContext = computed(() =>
  buildRealtimeTripContext({
    currentPosition: currentPosition.value,
    weather: weather.value,
    currentStop: currentStop.value,
    currentStopIndex: currentStopIndex.value,
    flattenedStops: flattenedStops.value,
    distanceToNextStopMeters: distanceToStop.value,
    persona: destinationVoice.value,
    now: new Date(clockNow.value)
  })
);

const locating = computed(() => locationMode.value === "locating");
const trackingEnabled = computed(() =>
  ["tracking", "following", "paused"].includes(locationMode.value)
);
const followingUser = computed(() => locationMode.value === "following");
const locationStatusText = computed(() => {
  if (locationMode.value === "locating") return "正在请求定位";
  if (locationMode.value === "following") return "正在实时跟随你的位置";
  if (locationMode.value === "paused") return "你刚刚拖动了地图，已暂停自动跟随";
  if (locationMode.value === "tracking") return "实时定位已开启，地图不自动跟随";
  if (locationMode.value === "error") return locateError.value || "定位暂时不可用";
  return "点击开始实时定位";
});
const locationButtonIcon = computed(() => {
  if (locationMode.value === "locating") return "bi bi-arrow-repeat animate-spin text-lg";
  if (locationMode.value === "following") return "bi bi-crosshair2 text-xl";
  if (trackingEnabled.value) return "bi bi-broadcast-pin text-lg";
  if (locationMode.value === "error") return "bi bi-exclamation-triangle text-lg";
  return "bi bi-crosshair2 text-xl";
});
const locationButtonTitle = computed(() => {
  if (locationMode.value === "locating") return "正在请求定位";
  if (locationMode.value === "following") return "点击切换为仅实时更新";
  if (locationMode.value === "paused" || locationMode.value === "tracking") {
    return "点击重新回到跟随模式";
  }
  if (locationMode.value === "error") return "重新尝试实时定位";
  return "开始实时定位";
});

const statusText = computed(() => {
  if (props.loading) return "正在更新路线规划";
  if (locationMode.value === "locating") return "正在获取第一次定位";
  if (trackingEnabled.value) return followingUser.value ? "正在实时跟随行程" : "正在实时监测行程";
  if (flattenedStops.value.length) return "等待定位更新";
  return "等待路线生成";
});

const weatherText = computed(() => {
  const current = weather.value?.current;
  if (!current) return "正在同步天气";
  const condition = current.condition?.text || "天气";
  const temp = Number.isFinite(current.temp_c) ? `${current.temp_c}°C` : "";
  return temp ? `${condition} · ${temp}` : condition;
});

const distanceToStop = computed(() => {
  if (!currentPosition.value || !currentStop.value) return NaN;
  return haversineDistance(
    currentPosition.value.lat,
    currentPosition.value.lng,
    currentStop.value.latitude,
    currentStop.value.longitude
  );
});

const distanceLabel = computed(() => formatDistance(distanceToStop.value));
const suggestionContextSummary = computed(() =>
  realtimeSuggestion.value?.contextSummary || buildSuggestionContextSummary(realtimeTripContext.value)
);
const statusRouteHint = computed(
  () => realtimeSuggestion.value?.nextStopNote || realtimeSuggestion.value?.routeNote || distanceLabel.value
);

const destinationExtras = computed(() => {
  const name = activeDestination.value?.name || "";
  const match = DESTINATION_EXTRAS.find((item) =>
    item.keys.some((key) => name.toLowerCase().includes(key.toLowerCase()))
  );
  return (
    match || {
      stayDuration: "建议停留 1.5 小时左右",
      pitfalls: [
        "优先完成最核心的体验，再考虑边角点位。",
        "如果现场人流偏多，不要在同一个点位停留过久。"
      ],
      foods: [
        { title: "附近补给点", desc: "适合落地后快速补充水分和能量。", rating: "4.5", lat: null, lng: null },
        { title: "本地风味店", desc: "优先找评分稳定、动线顺路的店。", rating: "4.6", lat: null, lng: null }
      ],
      photos: [
        { title: "入口建立空间感", desc: "先拍入口和主轴，帮助回忆完整动线。", bestTime: "人少时段", lat: null, lng: null },
        { title: "高点回望位", desc: "离开前拍一张全景，更容易留下记忆锚点。", bestTime: "离场前", lat: null, lng: null }
      ]
    }
  );
});

const destinationStayDuration = computed(
  () => destinationPayload.value?.stayDuration || destinationExtras.value?.stayDuration || getVisitDuration(activeDestination.value?.name)
);
const destinationPitfalls = computed(
  () =>
    (Array.isArray(destinationPayload.value?.pitfalls) && destinationPayload.value.pitfalls.length
      ? destinationPayload.value.pitfalls
      : destinationExtras.value?.pitfalls) || []
);
const destinationFoods = computed(() => destinationExtras.value?.foods || []);
const destinationPhotos = computed(() => destinationExtras.value?.photos || []);
const destinationNarrationSections = computed(() => ({
  intro:
    destinationPayload.value?.intro ||
    `你已经到 ${activeDestination.value?.name || "这一站"} 了，先把主体验区和节奏稳住，再决定要不要补周边点位。`,
  history:
    destinationPayload.value?.history ||
    `${activeDestination.value?.name || "当前景点"} 更适合边走边理解它的空间关系和文化背景，而不是匆匆掠过。`,
  playAdvice:
    destinationPayload.value?.playAdvice ||
    "先看最核心的区域，再安排拍照和补给，整体体验会更顺。"
}));
const destinationMapPoints = computed(() => {
  const centerStop = activeDestination.value;
  const points = [];

  if (canRenderStop(centerStop)) {
    points.push({
      type: "stop",
      title: centerStop.name,
      subtitle: "当前景点",
      lat: centerStop.latitude,
      lng: centerStop.longitude
    });
  }

  destinationFoods.value.forEach((item) => {
    const lat = toFiniteCoordinate(item.lat);
    const lng = toFiniteCoordinate(item.lng);
    if (!hasValidCoordinates(lat, lng)) return;
    points.push({
      type: "food",
      title: item.title,
      subtitle: `高评分美食 · ${item.rating || "推荐"}`,
      lat,
      lng
    });
  });

  destinationPhotos.value.forEach((item) => {
    const lat = toFiniteCoordinate(item.lat);
    const lng = toFiniteCoordinate(item.lng);
    if (!hasValidCoordinates(lat, lng)) return;
    points.push({
      type: "photo",
      title: item.title,
      subtitle: `拍照点 · ${item.bestTime || "推荐时段"}`,
      lat,
      lng
    });
  });

  return points;
});

const hasDestinationPanel = computed(() => Boolean(activeDestination.value));

function dayLabel(index) {
  return `第 ${index + 1} 天`;
}

function formatDistance(value) {
  if (!Number.isFinite(value)) return "--";
  if (value < 1000) return `${Math.round(value)} 米`;
  return `${(value / 1000).toFixed(1)} 公里`;
}

function getVisitDuration(name) {
  const text = String(name || "");
  if (text.includes("灵隐")) return "预计游览 2 至 3 小时";
  if (text.includes("西湖") || text.includes("望山桥")) return "预计游览 1.5 至 2 小时";
  if (text.includes("龙井")) return "预计游览 2 小时";
  return "预计游览 1.5 小时";
}

function haversineDistance(lat1, lon1, lat2, lon2) {
  const toRad = (deg) => (deg * Math.PI) / 180;
  const earthRadius = 6371000;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) * Math.sin(dLat / 2) +
    Math.cos(toRad(lat1)) *
      Math.cos(toRad(lat2)) *
      Math.sin(dLon / 2) *
      Math.sin(dLon / 2);
  return earthRadius * (2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a)));
}

function stopIdentity(stop) {
  if (!stop) return "";
  return String(stop.id ?? `${stop.name || "unknown"}-${stop.dayIndex ?? "x"}-${stop.stopIndex ?? "x"}`);
}

function canRenderStop(stop) {
  return Boolean(stop?.hasValidCoordinates && hasValidCoordinates(stop.latitude, stop.longitude));
}

function isAbortError(error) {
  return error instanceof DOMException
    ? error.name === "AbortError"
    : error?.name === "AbortError";
}

function getSuggestionMessage() {
  if (!currentStop.value) {
    return "生成路线后，这里会根据你的位置、天气和剩余路程给出提醒。";
  }

  const remaining = Math.max(flattenedStops.value.length - currentStopIndex.value - 1, 0);
  let message = `${currentStop.value.name} 距离你还有 ${distanceLabel.value}，${getVisitDuration(
    currentStop.value.name
  )}。`;

  if (weatherText.value.includes("雨")) {
    message += " 当前天气偏雨，建议提前准备雨具，并优先考虑室内补给点。";
  } else if (weatherText.value.includes("晴")) {
    message += " 当前天气不错，适合按路线继续推进，但注意补水和防晒。";
  } else {
    message += " 当前天气和路线节奏都比较平稳，可以继续前往。";
  }

  if (remaining > 0) {
    message += ` 完成这一站后，后面还有 ${remaining} 个景点待走。`;
  } else {
    message += " 这一站之后，今天的行程就接近收尾了。";
  }

  return message;
}

function buildFallbackRealtimeSuggestion(stop, extras = {}) {
  const context = realtimeTripContext.value;
  const remainingStops = Math.max((context.remainingRoute?.length || 1) - 1, 0);
  const etaText = context.etaMinutes ? `预计 ${context.etaMinutes} 分钟到达` : distanceLabel.value;
  const questionText = extras.question ? ` 你刚刚追问的是：${extras.question}` : "";

  return {
    title: `即将到达 ${stop?.name || "下一站"}`,
    contextSummary: buildSuggestionContextSummary(context),
    currentAdvice: getSuggestionMessage(),
    reason:
      `${weatherText.value}、${etaText}，系统会优先根据天气、动线和剩余 ${remainingStops} 站的节奏来调整。` +
      questionText,
    actionItems: [
      `先确认 ${stop?.name || "下一站"} 的核心动线，再决定是否补充周边 POI。`,
      weatherText.value.includes("雨")
        ? "天气偏湿，优先把室内或有遮挡的体验放在前面。"
        : "天气相对平稳，可以优先完成最值得看的主体区域。"
    ],
    quickQuestions: [
      "现在要不要先吃饭？",
      "这站适合停留多久？",
      "周边还有什么可逛？"
    ],
    nextStopNote: `下一站：${stop?.name || "未开始"} · ${etaText}`,
    routeNote:
      remainingStops > 0
        ? `后面还有 ${remainingStops} 站，建议把这一站控制在 ${getVisitDuration(stop?.name).replace("预计游览 ", "")}`
        : "这一站之后今天的行程就接近收尾了。",
    remainingTimeHint:
      context.remainingTimeMinutes > 0
        ? `整条剩余路线预估还需要约 ${context.remainingTimeMinutes} 分钟。`
        : "",
    source: "fallback"
  };
}

function emitSuggestionContext(payload = realtimeSuggestion.value) {
  if (activeDestination.value) {
    return;
  }

  if (!payload || !currentStop.value) {
    emit("context-change", { summary: "", stopName: "" });
    return;
  }

  emit("context-change", {
    stopName: currentStop.value.name,
    summary: [
      payload.currentAdvice,
      payload.reason,
      payload.routeNote,
      payload.remainingTimeHint,
      ...(payload.actionItems || [])
    ]
      .filter(Boolean)
      .join("\n")
  });
}

function clearSuggestionState({ preserveVisibility = false, clearContext = false } = {}) {
  suggestionRequestId += 1;
  suggestionAbortController?.abort();
  suggestionAbortController = null;
  suggestionLoading.value = false;
  realtimeSuggestion.value = null;
  suggestionQuestion.value = "";

  if (!preserveVisibility) {
    suggestionVisible.value = false;
  }

  if (clearContext && !activeDestination.value) {
    emit("context-change", { summary: "", stopName: "" });
  }
}

function createStopIcon(index, state) {
  const gradient =
    state === "active"
      ? "from-rose-500 to-red-500"
      : state === "visited"
        ? "from-slate-500 to-slate-400"
        : "from-blue-600 to-cyan-400";

  return L.divIcon({
    className: "travel-stop-icon",
    html: `<div class="h-10 w-10 -rotate-45 rounded-[50%_50%_50%_0] bg-gradient-to-br ${gradient} shadow-lg shadow-slate-900/30"><span class="flex h-full w-full rotate-45 items-center justify-center text-sm font-bold text-white">${index + 1}</span></div>`,
    iconSize: [40, 40],
    iconAnchor: [20, 34]
  });
}

function createUserIcon() {
  return L.divIcon({
    className: "travel-user-icon",
    html: `
      <div class="relative flex h-6 w-6 items-center justify-center">
        <span class="absolute h-6 w-6 rounded-full bg-blue-500"></span>
        <span class="absolute h-12 w-12 animate-ping rounded-full bg-sky-400/35"></span>
        <span class="relative h-3.5 w-3.5 rounded-full border-2 border-white bg-blue-700"></span>
      </div>
    `,
    iconSize: [24, 24],
    iconAnchor: [12, 12]
  });
}

function createDestinationPoiIcon(type = "poi") {
  const palette =
    type === "stop"
      ? {
          dot: "bg-rose-500",
          halo: "bg-rose-400/20",
          text: "景"
        }
      : type === "food"
        ? {
            dot: "bg-amber-500",
            halo: "bg-amber-300/20",
            text: "食"
          }
        : {
            dot: "bg-cyan-500",
            halo: "bg-cyan-300/20",
            text: "拍"
          };

  return L.divIcon({
    className: "travel-destination-poi-icon",
    html: `
      <div class="relative flex h-10 w-10 items-center justify-center">
        <span class="absolute h-10 w-10 rounded-full ${palette.halo}"></span>
        <span class="relative flex h-8 w-8 items-center justify-center rounded-full border-2 border-white/90 ${palette.dot} text-xs font-bold text-white shadow-lg shadow-slate-900/20">${palette.text}</span>
      </div>
    `,
    iconSize: [40, 40],
    iconAnchor: [20, 20]
  });
}

function applyBaseLayer() {
  if (!mapInstance) return;
  const url = mode.value === "satellite" ? SATELLITE_TILE_URL : VECTOR_TILE_URL;

  if (baseLayer) {
    baseLayer.remove();
  }

  baseLayer = L.tileLayer(url, {
    maxZoom: 18,
    attribution: "&copy; 高德地图"
  }).addTo(mapInstance);
}

function invalidateMapSize() {
  if (!mapInstance) return;

  window.requestAnimationFrame(() => {
    mapInstance?.invalidateSize({
      pan: false,
      animate: false
    });
  });
}

function ensureMap() {
  if (mapInstance || !mapElement.value) return;

  mapInstance = L.map(mapElement.value, {
    zoomControl: true,
    center: [30.2741, 120.1551],
    zoom: 12
  });
  mapInstance.on("dragstart", () => {
    if (followingUser.value && !suppressFollowPause) {
      locationMode.value = "paused";
    }
  });

  routeLayer = L.layerGroup().addTo(mapInstance);
  userLayer = L.layerGroup().addTo(mapInstance);
  destinationPoiLayer = L.layerGroup().addTo(mapInstance);
  applyBaseLayer();
  invalidateMapSize();
}

function focusOnStop(stop, zoom = 15) {
  if (!mapInstance || !canRenderStop(stop)) return;
  mapInstance.flyTo([stop.latitude, stop.longitude], zoom, {
    duration: 1.1
  });
}

function renderRoute() {
  ensureMap();
  if (!mapInstance || !routeLayer) return;

  routeLayer.clearLayers();
  destinationPoiLayer?.clearLayers();
  arrivalStopId = null;
  lastSuggestionStopId = null;
  clearSuggestionState({ clearContext: true });
  destinationRequestId += 1;
  destinationAbortController?.abort();
  destinationAbortController = null;
  currentStopIndex.value = 0;
  activeDestination.value = null;
  destinationPayload.value = null;
  emit("context-change", { summary: "", stopName: "" });

  if (!flattenedStops.value.length) {
    mapInstance.setView([30.2741, 120.1551], 12);
    return;
  }

  const latlngs = flattenedStops.value.map((stop) => [stop.latitude, stop.longitude]);
  L.polyline(latlngs, {
    color: "#2563eb",
    weight: 3,
    opacity: 0.92,
    dashArray: "8 10"
  }).addTo(routeLayer);

  flattenedStops.value.forEach((stop, index) => {
    const state = index === 0 ? "active" : "upcoming";
    const marker = L.marker([stop.latitude, stop.longitude], {
      icon: createStopIcon(index, state)
    });
    marker.on("click", () => openDestinationPanel(stop));
    marker.addTo(routeLayer);
  });

  const bounds = L.latLngBounds(latlngs);
  mapInstance.fitBounds(bounds, {
    padding: [48, 48]
  });
  invalidateMapSize();
}

function renderUserPosition() {
  if (!userLayer) return;
  userLayer.clearLayers();
  if (!currentPosition.value) return;

  if (Number.isFinite(currentAccuracy.value) && currentAccuracy.value > 0) {
    L.circle([currentPosition.value.lat, currentPosition.value.lng], {
      radius: currentAccuracy.value,
      color: "#38bdf8",
      weight: 1.5,
      opacity: 0.7,
      fillColor: "#38bdf8",
      fillOpacity: 0.12
    }).addTo(userLayer);
  }

  L.marker([currentPosition.value.lat, currentPosition.value.lng], {
    icon: createUserIcon()
  }).addTo(userLayer);
}

function renderDestinationHighlights() {
  if (!destinationPoiLayer) return;
  destinationPoiLayer.clearLayers();

  if (!activeDestination.value || !destinationMapPoints.value.length) {
    return;
  }

  const latlngs = [];
  destinationMapPoints.value.forEach((point) => {
    latlngs.push([point.lat, point.lng]);
    L.marker([point.lat, point.lng], {
      icon: createDestinationPoiIcon(point.type)
    }).addTo(destinationPoiLayer);
  });

  if (latlngs.length >= 2) {
    L.polyline(latlngs, {
      color: "#fb7185",
      weight: 2.5,
      opacity: 0.85,
      dashArray: "6 8"
    }).addTo(destinationPoiLayer);
  }
}

function focusDestinationHighlights() {
  if (!mapInstance || !destinationMapPoints.value.length) {
    return;
  }

  if (destinationMapPoints.value.length === 1) {
    mapInstance.flyTo([destinationMapPoints.value[0].lat, destinationMapPoints.value[0].lng], 15, {
      duration: 1.1
    });
    return;
  }

  const bounds = L.latLngBounds(destinationMapPoints.value.map((point) => [point.lat, point.lng]));
  mapInstance.fitBounds(bounds, {
    padding: [72, 72]
  });
}

async function syncWeather(target) {
  if (!canRenderStop(target) && !hasValidCoordinates(target?.lat, target?.lng)) return;
  const lat = target?.lat ?? target?.latitude;
  const lng = target?.lng ?? target?.longitude;
  const now = Date.now();
  if (
    weather.value &&
    lastWeatherPosition &&
    hasValidCoordinates(lastWeatherPosition.lat, lastWeatherPosition.lng) &&
    hasValidCoordinates(lat, lng) &&
    now - lastWeatherSyncAt < 10 * 60 * 1000 &&
    haversineDistance(lastWeatherPosition.lat, lastWeatherPosition.lng, lat, lng) < 500
  ) {
    return;
  }
  weatherLoading.value = true;
  try {
    weather.value = await fetchRealtimeWeather(lat, lng);
    lastWeatherSyncAt = now;
    lastWeatherPosition = { lat, lng };
  } catch (error) {
    locateError.value = error instanceof Error ? `天气同步失败：${error.message}` : "天气同步失败，但不影响定位";
  } finally {
    weatherLoading.value = false;
  }
}

function setFollowPauseSuppressed(duration = 1200) {
  suppressFollowPause = true;
  if (suppressFollowPauseTimer) {
    window.clearTimeout(suppressFollowPauseTimer);
  }
  suppressFollowPauseTimer = window.setTimeout(() => {
    suppressFollowPause = false;
  }, duration);
}

function setLocationError(message) {
  locateError.value = message;
  locationMode.value = "error";
}

function getLocationUnavailableReason() {
  if (!navigator.geolocation) {
    return "当前浏览器不支持定位";
  }

  const isLocalhost = ["localhost", "127.0.0.1"].includes(window.location.hostname);
  if (!window.isSecureContext && !isLocalhost) {
    return "当前环境不支持持续定位，请使用 HTTPS 或受信任的内网环境";
  }

  return "";
}

async function readGeolocationPermission() {
  if (!navigator.permissions?.query) {
    return "prompt";
  }

  try {
    const status = await navigator.permissions.query({ name: "geolocation" });
    return status.state;
  } catch {
    return "prompt";
  }
}

function recenterToUser({ forceZoom = false, enterFollowing = false } = {}) {
  if (!mapInstance || !currentPosition.value) return;

  const targetZoom = forceZoom ? Math.max(mapInstance.getZoom(), 16) : mapInstance.getZoom();
  setFollowPauseSuppressed(forceZoom ? 1400 : 1000);

  if (forceZoom) {
    mapInstance.flyTo([currentPosition.value.lat, currentPosition.value.lng], targetZoom, {
      duration: 1.1
    });
  } else {
    mapInstance.panTo([currentPosition.value.lat, currentPosition.value.lng], {
      animate: true,
      duration: 0.8
    });
  }

  if (enterFollowing) {
    locationMode.value = "following";
  }
}

function updateLocationModeAfterSuccess({ enterFollowing = false } = {}) {
  if (enterFollowing) {
    locationMode.value = "following";
    return;
  }

  if (locationMode.value === "paused" || locationMode.value === "following") {
    return;
  }

  locationMode.value = "tracking";
}

function handleLocationSuccess(position, { enterFollowing = false } = {}) {
  const lat = position?.coords?.latitude;
  const lng = position?.coords?.longitude;
  if (!hasValidCoordinates(lat, lng)) {
    setLocationError("当前位置坐标异常，请稍后再试");
    return;
  }

  locateError.value = "";
  previewMode.value = false;
  lastPosition.value = currentPosition.value ? { ...currentPosition.value } : null;
  currentPosition.value = { lat, lng };
  currentAccuracy.value = Number.isFinite(position?.coords?.accuracy) ? position.coords.accuracy : null;
  lastUpdatedAt.value = new Date().toISOString();

  renderUserPosition();
  updateLocationModeAfterSuccess({ enterFollowing });

  if (followingUser.value) {
    recenterToUser({
      forceZoom: enterFollowing,
      enterFollowing: true
    });
  }

  syncWeather(currentPosition.value);
  evaluateJourney();
}

function handleLocationError(error, { keepTracking = false } = {}) {
  const code = error?.code;
  let message = "定位失败，请稍后再试";

  if (code === 1) {
    message = "定位权限被拒绝，请在浏览器中允许位置访问";
  } else if (code === 2) {
    message = "当前位置暂不可用，请确认系统定位已开启";
  } else if (code === 3) {
    message = "定位超时，请在信号更稳定的位置重试";
  }

  if (keepTracking && trackingEnabled.value) {
    locateError.value = message;
    return;
  }

  previewMode.value = flattenedStops.value.length > 0;
  setLocationError(message);
  suggestionVisible.value = flattenedStops.value.length > 0;
}

function stopLiveLocation() {
  if (geolocationWatchId.value != null && navigator.geolocation) {
    navigator.geolocation.clearWatch(geolocationWatchId.value);
  }
  geolocationWatchId.value = null;
  locationMode.value = "idle";
  locateError.value = "";
  currentAccuracy.value = null;
  currentPosition.value = null;
  lastUpdatedAt.value = "";
  previewMode.value = flattenedStops.value.length > 0;
  userLayer?.clearLayers();
}

function startLiveLocation({ enterFollowing = true } = {}) {
  ensureMap();
  const unavailableReason = getLocationUnavailableReason();
  if (unavailableReason) {
    setLocationError(unavailableReason);
    previewMode.value = true;
    return;
  }

  locateError.value = "";
  locationMode.value = "locating";

  if (geolocationWatchId.value != null && navigator.geolocation) {
    navigator.geolocation.clearWatch(geolocationWatchId.value);
  }

  geolocationWatchId.value = navigator.geolocation.watchPosition(
    (position) => {
      const shouldFollow = enterFollowing && ["locating", "idle", "error"].includes(locationMode.value);
      handleLocationSuccess(position, { enterFollowing: shouldFollow });
    },
    (error) => {
      handleLocationError(error, { keepTracking: trackingEnabled.value });
    },
    {
      enableHighAccuracy: true,
      timeout: 15000,
      maximumAge: 0
    }
  );
}

async function requestInitialLocation() {
  const permissionState = await readGeolocationPermission();
  if (permissionState === "denied") {
    setLocationError("定位权限已被拒绝，请在浏览器设置中重新开启位置权限");
    previewMode.value = flattenedStops.value.length > 0;
    return;
  }

  startLiveLocation({ enterFollowing: true });
}

function toggleLiveLocation() {
  if (locationMode.value === "locating") {
    return;
  }

  if (locationMode.value === "following") {
    locationMode.value = "tracking";
    locateError.value = "";
    return;
  }

  if (locationMode.value === "paused" || locationMode.value === "tracking") {
    if (currentPosition.value) {
      recenterToUser({ forceZoom: true, enterFollowing: true });
    } else {
      requestInitialLocation();
    }
    return;
  }

  requestInitialLocation();
}

function closeDestinationPanel() {
  destinationRequestId += 1;
  destinationAbortController?.abort();
  destinationAbortController = null;
  activeDestination.value = null;
  destinationLoading.value = false;
  destinationPayload.value = null;
  destinationPoiLayer?.clearLayers();
  emitSuggestionContext();
}

async function openDestinationPanel(stop, options = {}) {
  if (!canRenderStop(stop)) return;
  const { preserveTab = false } = options;
  const requestId = destinationRequestId + 1;
  const requestVoice = destinationVoice.value;
  const requestStopKey = stopIdentity(stop);
  const controller = new AbortController();

  destinationRequestId = requestId;
  destinationAbortController?.abort();
  destinationAbortController = controller;
  activeDestination.value = stop;
  destinationLoading.value = true;
  destinationTab.value = preserveTab ? destinationTab.value : "route";
  destinationPayload.value = null;
  destinationWeatherText.value = weatherText.value;
  renderDestinationHighlights();
  focusDestinationHighlights();

  try {
    const payload = await fetchDestinationCompanion({
      stop_name: stop.name,
      persona: requestVoice,
      weather_text: weatherText.value,
      description: stop.description || ""
    }, {
      signal: controller.signal
    });

    if (
      requestId !== destinationRequestId ||
      requestStopKey !== stopIdentity(activeDestination.value)
    ) {
      return;
    }

    destinationPayload.value = payload;
    destinationWeatherText.value = weatherText.value;
    emit("context-change", {
      stopName: stop.name,
      summary: [
        payload.summary,
        payload.intro,
        payload.history,
        payload.playAdvice,
        ...(payload.route_steps || []).map((item, index) => `${index + 1}. ${item.title}：${item.desc}`),
        ...(payload.tips || []),
        ...(payload.pitfalls || [])
      ]
        .filter(Boolean)
        .join("\n")
    });
  } catch (error) {
    if (isAbortError(error)) {
      return;
    }

    if (
      requestId !== destinationRequestId ||
      requestStopKey !== stopIdentity(activeDestination.value)
    ) {
      return;
    }

    destinationPayload.value = {
      summary: `${stop.name} 的讲解内容正在整理中，先给你一版简要说明。`,
      stayDuration: destinationExtras.value?.stayDuration || getVisitDuration(stop.name),
      intro: `你已经到 ${stop.name} 了，先别急着全走开，先把最值得体验的主体区域稳稳看完。`,
      history: stop.description || `${stop.name} 更适合边走边建立空间感，再慢慢补细节和背景。`,
      playAdvice: `结合 ${weatherText.value}，建议先走核心区域，再顺手补拍照点和补给点。`,
      narration: `你已经到 ${stop.name} 了，先稳住主体验区的节奏。 ${stop.description || `${stop.name} 更适合边走边建立空间感，再慢慢补细节和背景。`} 结合 ${weatherText.value}，建议先走核心区域，再顺手补拍照点和补给点。`,
      route_steps: [
        { title: "入口建立方向感", desc: "先看入口和主轴，再决定先走哪一段。" },
        { title: "优先核心体验区", desc: "把最重要的主体区域先看完整，避免体力被边角信息消耗。" },
        { title: "收尾与补给", desc: "离开前留一点时间给休息、拍照和继续追问。" }
      ],
      tips: ["建议先沿主轴慢慢逛，边走边看会更舒服。"],
      pitfalls: destinationExtras.value?.pitfalls || [],
      fallback: true
    };
    destinationWeatherText.value = weatherText.value;
    emit("context-change", {
      stopName: stop.name,
      summary: [
        destinationPayload.value.intro,
        destinationPayload.value.history,
        destinationPayload.value.playAdvice,
        ...(destinationPayload.value.route_steps || []).map((item, index) => `${index + 1}. ${item.title}：${item.desc}`)
      ]
        .filter(Boolean)
        .join("\n")
    });
  } finally {
    if (requestId === destinationRequestId) {
      destinationLoading.value = false;
    }
    if (destinationAbortController === controller) {
      destinationAbortController = null;
    }
  }
}

async function requestRealtimeSuggestion({ reason = "auto", question = "", action = "", silent = false } = {}) {
  if (!currentStop.value) {
    clearSuggestionState({ preserveVisibility: true, clearContext: true });
    return;
  }

  const requestId = suggestionRequestId + 1;
  const requestStopKey = stopIdentity(currentStop.value);
  const controller = new AbortController();

  suggestionRequestId = requestId;
  suggestionAbortController?.abort();
  suggestionAbortController = controller;
  suggestionLoading.value = true;

  if (!silent) {
    suggestionVisible.value = true;
  }

  try {
    const payload = await fetchRealtimeTripSuggestion(
      {
        ...realtimeTripContext.value,
        reason,
        action,
        question: question || undefined
      },
      {
        signal: controller.signal
      }
    );

    if (
      requestId !== suggestionRequestId ||
      requestStopKey !== stopIdentity(currentStop.value)
    ) {
      return;
    }

    realtimeSuggestion.value = payload;
    if (!activeDestination.value) {
      emitSuggestionContext(payload);
    }
    if (question) {
      suggestionQuestion.value = "";
    }
  } catch (error) {
    if (isAbortError(error)) {
      return;
    }

    if (
      requestId !== suggestionRequestId ||
      requestStopKey !== stopIdentity(currentStop.value)
    ) {
      return;
    }

    realtimeSuggestion.value = buildFallbackRealtimeSuggestion(currentStop.value, {
      question,
      action,
      reason
    });
    if (!activeDestination.value) {
      emitSuggestionContext(realtimeSuggestion.value);
    }
    if (question) {
      suggestionQuestion.value = "";
    }
  } finally {
    if (requestId === suggestionRequestId) {
      suggestionLoading.value = false;
    }
    if (suggestionAbortController === controller) {
      suggestionAbortController = null;
    }
  }
}

function evaluateJourney() {
  if (!currentStop.value) return;

  if (!Number.isFinite(distanceToStop.value)) {
    suggestionVisible.value = false;
    return;
  }

  const currentStopKey = stopIdentity(currentStop.value);

  if (distanceToStop.value <= 1200 && lastSuggestionStopId !== currentStopKey) {
    lastSuggestionStopId = currentStopKey;
    requestRealtimeSuggestion({ reason: "approaching" });
    if (!followingUser.value) {
      focusOnStop(currentStop.value, 14);
    }
  }

  if (distanceToStop.value <= 150 && arrivalStopId !== currentStopKey) {
    arrivalStopId = currentStopKey;
    suggestionVisible.value = false;
    openDestinationPanel(currentStop.value);
    currentStopIndex.value = Math.min(currentStopIndex.value + 1, flattenedStops.value.length - 1);
  }
}

function sendSuggestionPrompt(action) {
  if (!currentStop.value) return;
  if (action === "ask") {
    sendSuggestionQuestion();
    return;
  }
  requestRealtimeSuggestion({
    reason: "action",
    action,
    silent: false
  });
}

function sendSuggestionQuestion() {
  const question = suggestionQuestion.value.trim();
  if (!question) return;
  requestRealtimeSuggestion({
    reason: "followup",
    question,
    silent: false
  });
}

function handleQuickQuestion(question) {
  if (!question) {
    return;
  }
  suggestionQuestion.value = question;
  sendSuggestionQuestion();
}

function sendDestinationQuestion() {
  if (!destinationQuestion.value.trim()) return;

  emit(
    "agent-question",
    `我现在在 ${activeDestination.value?.name || "当前景点"}，请结合当前讲解上下文继续回答：${destinationQuestion.value.trim()}`
  );
  destinationQuestion.value = "";
}

function playNarration() {
  if (!destinationPayload.value?.narration || !window.speechSynthesis) return;
  window.speechSynthesis.cancel();
  narrationPlaying.value = true;
  const utterance = new SpeechSynthesisUtterance(destinationPayload.value.narration);
  utterance.lang = "zh-CN";
  utterance.onend = () => {
    narrationPlaying.value = false;
  };
  window.speechSynthesis.speak(utterance);
}

watch(mode, applyBaseLayer);

watch(
  () => props.routes,
  async () => {
    await nextTick();
    renderRoute();
    if (currentStop.value && !currentPosition.value) {
      syncWeather({
        lat: currentStop.value.latitude,
        lng: currentStop.value.longitude
      });
    }
    if (flattenedStops.value[0]) {
      destinationWeatherText.value = weatherText.value;
    }
  },
  { deep: true, immediate: true }
);

watch(destinationVoice, () => {
  if (activeDestination.value) {
    openDestinationPanel(activeDestination.value, { preserveTab: true });
  }
  if (suggestionVisible.value && currentStop.value) {
    requestRealtimeSuggestion({ reason: "persona_change", silent: true });
  }
});

watch(
  hasDestinationPanel,
  async (visible) => {
    await nextTick();
    invalidateMapSize();

    if (visible && activeDestination.value) {
      focusDestinationHighlights();
      return;
    }

    if (currentStop.value && !followingUser.value) {
      focusOnStop(currentStop.value, 14);
    }
  }
);

watch(currentStopIndex, () => {
  if (currentStop.value && !trackingEnabled.value) {
    focusOnStop(currentStop.value, 14);
  }
});

watch(
  currentStop,
  (stop, previousStop) => {
    const stopChanged = stopIdentity(stop) !== stopIdentity(previousStop);
    if (!stop) {
      clearSuggestionState({ clearContext: true });
      return;
    }

    if (!currentPosition.value && canRenderStop(stop)) {
      syncWeather({
        lat: stop.latitude,
        lng: stop.longitude
      });
    }

    if (activeDestination.value || !stopChanged) {
      return;
    }

    if (previewMode.value || !currentPosition.value) {
      requestRealtimeSuggestion({
        reason: previousStop ? "stop_change" : "route_ready",
        silent: false
      });
    }
  },
  { immediate: true }
);

watch(weatherText, (nextText, previousText) => {
  if (!currentStop.value || !suggestionVisible.value || !previousText || nextText === previousText) {
    return;
  }

  requestRealtimeSuggestion({
    reason: "weather_change",
    silent: true
  });
});

watch(flattenedStops, (stops) => {
  if (!stops.length) {
    currentStopIndex.value = 0;
    return;
  }

  if (currentStopIndex.value >= stops.length) {
    currentStopIndex.value = stops.length - 1;
  }
});

onMounted(() => {
  ensureMap();
  if (window.ResizeObserver && mapViewportRef.value) {
    mapResizeObserver = new ResizeObserver(() => {
      invalidateMapSize();
    });
    mapResizeObserver.observe(mapViewportRef.value);
  }
  if (flattenedStops.value.length) {
    previewMode.value = true;
    suggestionVisible.value = true;
  }
  clockTimer = window.setInterval(() => {
    clockNow.value = Date.now();
  }, 60000);
  nextTick(() => {
    invalidateMapSize();
  });
});

watch(clockNow, () => {
  if (!currentStop.value || !suggestionVisible.value) {
    return;
  }

  requestRealtimeSuggestion({
    reason: "time_change",
    silent: true
  });
});

onBeforeUnmount(() => {
  if (geolocationWatchId.value != null && navigator.geolocation) {
    navigator.geolocation.clearWatch(geolocationWatchId.value);
  }
  if (clockTimer) {
    window.clearInterval(clockTimer);
  }
  if (suppressFollowPauseTimer) {
    window.clearTimeout(suppressFollowPauseTimer);
  }
  suggestionAbortController?.abort();
  destinationAbortController?.abort();
  mapResizeObserver?.disconnect();
  mapResizeObserver = null;
  if (window.speechSynthesis) {
    window.speechSynthesis.cancel();
  }
  if (mapInstance) {
    mapInstance.remove();
  }
});
</script>

<template>
  <section class="glass-panel min-w-0 overflow-hidden">
    <div class="flex items-center justify-between border-b border-slate-200/70 px-6 py-5">
      <div>
        <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">路线地图</p>
        <h2 class="mt-1 text-lg font-semibold text-slate-900">按路线看地图</h2>
      </div>
      <div class="flex items-center gap-3">
        <div class="inline-flex rounded-full border border-white/70 bg-white/85 p-1">
          <button
            type="button"
            class="rounded-full px-4 py-2 text-sm font-medium transition"
            :class="mode === 'satellite' ? 'bg-blue-600 text-white shadow' : 'text-slate-600'"
            @click="mode = 'satellite'"
          >
            卫星底图
          </button>
          <button
            type="button"
            class="rounded-full px-4 py-2 text-sm font-medium transition"
            :class="mode === 'vector' ? 'bg-blue-600 text-white shadow' : 'text-slate-600'"
            @click="mode = 'vector'"
          >
            城市底图
          </button>
        </div>
      </div>
    </div>

    <div class="grid min-h-[760px]" :class="hasDestinationPanel ? 'xl:grid-cols-[minmax(0,1fr)_420px]' : ''">
      <div class="min-h-0 min-w-0 flex flex-col">
        <div
          ref="mapViewportRef"
          class="relative min-h-[620px] flex-1 overflow-hidden bg-gradient-to-b from-ink-950 to-ink-900"
        >
          <div ref="mapElement" class="travel-map-canvas h-full w-full"></div>

          <aside
            class="absolute left-6 top-6 z-[900] w-72 overflow-hidden rounded-[26px] border border-white/20 bg-ink-950/78 text-white shadow-2xl backdrop-blur-xl"
          >
            <div class="flex items-center justify-between border-b border-white/10 px-5 py-4">
              <div>
                <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">行程进度</p>
                <h3 class="mt-1 text-lg font-semibold">{{ nextStopLabel }}</h3>
              </div>
              <span class="rounded-full border border-white/10 bg-white/10 px-3 py-1 text-xs text-slate-200">
                共 {{ flattenedStops.length }} 站
              </span>
            </div>
            <div class="panel-scrollbar max-h-[540px] space-y-3 overflow-y-auto px-4 py-4">
              <div
                v-if="invalidStopCount"
                class="rounded-2xl border border-amber-300/20 bg-amber-400/10 px-4 py-3 text-xs leading-6 text-amber-100"
              >
                已忽略 {{ invalidStopCount }} 个坐标异常站点，地图只显示可定位的景点。
              </div>
              <article
                v-for="(stop, index) in flattenedStops"
                :key="`${stop.id}-${index}`"
                class="rounded-2xl border px-4 py-3 transition"
                :class="
                  index === currentStopIndex
                    ? 'border-cyan-300/40 bg-cyan-400/10'
                    : index < currentStopIndex
                      ? 'border-white/10 bg-white/5 opacity-70'
                      : 'border-white/10 bg-white/10'
                "
              >
                <div class="flex items-start gap-3">
                  <div
                    class="flex h-9 w-9 shrink-0 items-center justify-center rounded-full text-sm font-bold"
                    :class="
                      index === currentStopIndex
                        ? 'bg-gradient-to-br from-rose-500 to-red-500'
                        : index < currentStopIndex
                          ? 'bg-slate-500'
                          : 'bg-gradient-to-br from-blue-600 to-cyan-400'
                    "
                  >
                    {{ index + 1 }}
                  </div>
                  <div class="min-w-0">
                    <p class="font-semibold leading-6 text-white">{{ stop.name }}</p>
                    <p class="text-xs text-slate-300">{{ dayLabel(stop.dayIndex) }} · 待前往</p>
                  </div>
                </div>
              </article>
            </div>
          </aside>

          <button
            type="button"
            class="absolute bottom-6 right-6 z-[950] flex h-14 w-14 items-center justify-center rounded-2xl border border-white/70 bg-white/90 text-slate-800 shadow-xl shadow-slate-900/20 transition hover:-translate-y-0.5"
            :class="
              followingUser
                ? 'ring-2 ring-cyan-400/80'
                : trackingEnabled
                  ? 'ring-2 ring-blue-300/70'
                  : ''
            "
            :title="locationButtonTitle"
            @click="toggleLiveLocation"
          >
            <i :class="locationButtonIcon"></i>
          </button>

          <div
            class="absolute bottom-24 right-6 z-[955] min-w-[210px] rounded-2xl border border-white/70 bg-white/92 px-4 py-3 text-sm text-slate-700 shadow-xl shadow-slate-900/15 backdrop-blur"
          >
            <div class="flex items-start justify-between gap-3">
              <div>
                <p class="font-medium text-slate-900">{{ locationStatusText }}</p>
                <p v-if="lastUpdatedAt" class="mt-1 text-xs text-slate-500">
                  最近更新：{{ new Date(lastUpdatedAt).toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", second: "2-digit" }) }}
                  <span v-if="currentAccuracy"> · 精度约 {{ Math.round(currentAccuracy) }} 米</span>
                </p>
              </div>
              <button
                v-if="trackingEnabled"
                type="button"
                class="rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-semibold text-slate-500"
                @click="stopLiveLocation"
              >
                停止
              </button>
            </div>
          </div>

          <div
            v-if="locateError"
            class="absolute left-1/2 top-6 z-[980] -translate-x-1/2 rounded-full bg-rose-500/90 px-4 py-2 text-sm text-white shadow-lg"
          >
            {{ locateError }}
          </div>

          <RealtimeSuggestionCard
            :visible="suggestionVisible"
            :collapsed="suggestionCollapsed"
            :loading="suggestionLoading"
            :current-stop="currentStop"
            :weather-text="weatherText"
            :distance-label="distanceLabel"
            :visit-duration-label="getVisitDuration(currentStop?.name)"
            :context-summary="suggestionContextSummary"
            :suggestion="realtimeSuggestion"
            :question="suggestionQuestion"
            @toggle-collapse="suggestionCollapsed = !suggestionCollapsed"
            @run-action="sendSuggestionPrompt"
            @update:question="suggestionQuestion = $event"
            @submit-question="sendSuggestionQuestion"
            @quick-question="handleQuickQuestion"
          />
        </div>

        <div class="border-t border-white/10 bg-ink-950/88 px-6 py-5 text-white backdrop-blur-xl">
          <div class="flex flex-col gap-3 md:flex-row md:items-center md:justify-between">
            <div class="flex items-center gap-3">
              <span class="h-3 w-3 rounded-full bg-cyan-300 shadow-[0_0_0_8px_rgba(103,232,249,0.16)]"></span>
              <span class="font-medium">{{ statusText }}</span>
            </div>
            <div class="flex flex-wrap items-center gap-4 text-sm text-slate-200">
              <span>下一站：{{ nextStopLabel }}</span>
              <span>{{ statusRouteHint }}</span>
            </div>
          </div>
        </div>
      </div>

      <aside
        v-if="hasDestinationPanel"
        class="panel-scrollbar min-h-0 overflow-y-auto border-t border-slate-200/70 bg-white/86 p-5 backdrop-blur-xl xl:border-l xl:border-t-0"
      >
        <div class="flex h-full min-h-0 flex-col">
          <div class="flex items-start justify-between gap-4 border-b border-slate-200/70 pb-4">
            <div>
              <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">到站导览</p>
              <h3 class="mt-1 text-2xl font-semibold text-slate-900">{{ activeDestination.name }}</h3>
              <p class="mt-2 text-sm leading-6 text-slate-600">{{ destinationPayload?.summary || "到站后这里会显示微观路线和现场讲解。" }}</p>
            </div>
            <div class="space-y-3 text-right">
              <div class="rounded-full bg-cyan-50 px-3 py-1 text-sm font-medium text-cyan-700">{{ destinationWeatherText }}</div>
              <button
                type="button"
                class="rounded-full bg-slate-100 p-2 text-slate-500"
                @click="closeDestinationPanel"
              >
                <i class="bi bi-x-lg"></i>
              </button>
            </div>
          </div>

          <div class="mt-4 flex flex-wrap items-center gap-3">
            <span class="rounded-full bg-rose-50 px-3 py-2 text-xs font-semibold text-rose-700">{{ destinationStayDuration }}</span>
            <span class="rounded-full bg-slate-100 px-3 py-2 text-xs font-semibold text-slate-600">地图已同步周边推荐点</span>
            <button
              type="button"
              class="rounded-full px-4 py-2 text-sm font-medium transition"
              :class="destinationTab === 'route' ? 'bg-blue-600 text-white' : 'bg-slate-100 text-slate-600'"
              @click="destinationTab = 'route'"
            >
              景点路线
            </button>
            <button
              type="button"
              class="rounded-full px-4 py-2 text-sm font-medium transition"
              :class="destinationTab === 'food' ? 'bg-blue-600 text-white' : 'bg-slate-100 text-slate-600'"
              @click="destinationTab = 'food'"
            >
              附近美食
            </button>
            <button
              type="button"
              class="rounded-full px-4 py-2 text-sm font-medium transition"
              :class="destinationTab === 'photo' ? 'bg-blue-600 text-white' : 'bg-slate-100 text-slate-600'"
              @click="destinationTab = 'photo'"
            >
              拍照打卡
            </button>
          </div>

          <div class="panel-scrollbar mt-4 min-h-0 flex-1 space-y-4 overflow-y-auto">
            <div v-if="destinationLoading" class="space-y-3">
              <div class="h-20 animate-pulse rounded-2xl bg-slate-200/70"></div>
              <div class="h-20 animate-pulse rounded-2xl bg-slate-200/60"></div>
              <div class="h-20 animate-pulse rounded-2xl bg-slate-200/50"></div>
            </div>

            <template v-else>
              <div v-if="destinationTab === 'route'" class="space-y-3">
                <article class="rounded-[24px] border border-slate-200 bg-white/90 p-4 shadow-sm">
                  <p class="text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">口语化讲解</p>
                  <p class="mt-2 text-sm leading-7 text-slate-700">{{ destinationNarrationSections.intro }}</p>
                </article>
                <article class="rounded-[24px] border border-slate-200 bg-white/90 p-4 shadow-sm">
                  <p class="text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">历史 / 文化背景</p>
                  <p class="mt-2 text-sm leading-7 text-slate-700">{{ destinationNarrationSections.history }}</p>
                </article>
                <article class="rounded-[24px] border border-slate-200 bg-cyan-50/80 p-4 shadow-sm">
                  <p class="text-xs font-semibold uppercase tracking-[0.22em] text-cyan-700">游玩 / 拍照建议</p>
                  <p class="mt-2 text-sm leading-7 text-cyan-900">{{ destinationNarrationSections.playAdvice }}</p>
                </article>
                <article
                  v-for="(step, index) in destinationPayload?.route_steps || []"
                  :key="`${step.title}-${index}`"
                  class="rounded-2xl border border-slate-200 bg-white/90 p-4 shadow-sm"
                >
                  <p class="text-sm font-semibold text-slate-900">{{ index + 1 }}. {{ step.title }}</p>
                  <p class="mt-2 text-sm leading-6 text-slate-600">{{ step.desc }}</p>
                </article>
              </div>

              <div v-else-if="destinationTab === 'food'" class="grid gap-3">
                <article
                  v-for="item in destinationFoods"
                  :key="item.title"
                  class="rounded-2xl border border-slate-200 bg-white/90 p-4 shadow-sm"
                >
                  <div class="mb-3 flex h-28 items-center justify-center rounded-2xl bg-slate-100 text-sm text-slate-400">图片占位</div>
                  <div class="flex items-center justify-between gap-3">
                    <p class="font-semibold text-slate-900">{{ item.title }}</p>
                    <span class="rounded-full bg-amber-50 px-3 py-1 text-xs font-semibold text-amber-700">{{ item.rating || "高分推荐" }}</span>
                  </div>
                  <p class="mt-2 text-sm leading-6 text-slate-600">{{ item.desc }}</p>
                </article>
              </div>

              <div v-else class="grid gap-3">
                <article
                  v-for="item in destinationPhotos"
                  :key="item.title"
                  class="rounded-2xl border border-slate-200 bg-white/90 p-4 shadow-sm"
                >
                  <div class="mb-3 flex h-28 items-center justify-center rounded-2xl bg-slate-100 text-sm text-slate-400">示例照片占位</div>
                  <div class="flex items-center justify-between gap-3">
                    <p class="font-semibold text-slate-900">{{ item.title }}</p>
                    <span class="rounded-full bg-cyan-50 px-3 py-1 text-xs font-semibold text-cyan-700">{{ item.bestTime || "推荐时段" }}</span>
                  </div>
                  <p class="mt-2 text-sm leading-6 text-slate-600">{{ item.desc }}</p>
                </article>
              </div>
            </template>
          </div>

          <div class="mt-4 rounded-[26px] bg-ink-900 px-4 py-4 text-white">
            <div class="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p class="text-[11px] font-semibold uppercase tracking-[0.24em] text-slate-400">随行讲解</p>
                <p class="mt-1 text-base font-semibold">伴游讲解</p>
              </div>
              <div class="flex items-center gap-3">
                <select v-model="destinationVoice" class="rounded-2xl border border-white/10 bg-white/10 px-3 py-2 text-sm text-white">
                  <option class="text-slate-900" value="gentle">温柔体贴型</option>
                  <option class="text-slate-900" value="sunny">开朗阳光型</option>
                </select>
                <button
                  type="button"
                  class="rounded-2xl bg-gradient-to-r from-blue-600 to-cyan-500 px-4 py-2 text-sm font-semibold text-white"
                  @click="playNarration"
                >
                  {{ narrationPlaying ? "讲解中" : "播放讲解" }}
                </button>
              </div>
            </div>

            <p class="mt-4 text-sm leading-7 text-slate-200">{{ destinationPayload?.narration || "到站后，这里会自动生成贴合当前景点和人设的讲解内容。" }}</p>

            <div v-if="destinationPayload?.tips?.length" class="mt-4 space-y-2">
              <div
                v-for="(tip, index) in destinationPayload.tips"
                :key="`${tip}-${index}`"
                class="rounded-2xl bg-white/10 px-3 py-2 text-sm text-slate-200"
              >
                {{ tip }}
              </div>
            </div>

            <div v-if="destinationPitfalls.length" class="mt-4 space-y-2">
              <p class="text-[11px] font-semibold uppercase tracking-[0.24em] text-slate-400">避坑提醒</p>
              <div
                v-for="(tip, index) in destinationPitfalls"
                :key="`${tip}-${index}`"
                class="rounded-2xl bg-rose-400/10 px-3 py-2 text-sm text-rose-100"
              >
                {{ tip }}
              </div>
            </div>

            <div class="mt-4 flex gap-3">
              <input
                v-model="destinationQuestion"
                type="text"
                class="flex-1 rounded-2xl border border-white/10 bg-white/10 px-4 py-3 text-sm text-white outline-none placeholder:text-slate-400"
                placeholder="继续追问：这里最值得看的是什么？"
                @keydown.enter.prevent="sendDestinationQuestion"
              />
              <button
                type="button"
                class="rounded-2xl bg-white px-4 py-3 text-sm font-semibold text-slate-900"
                @click="sendDestinationQuestion"
              >
                发送
              </button>
            </div>
          </div>
        </div>
      </aside>
    </div>
  </section>
</template>

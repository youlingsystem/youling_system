import { computed, reactive, ref } from "vue";
import { extractPreferences, fetchPreTripPlan, fetchUnifiedData, streamPlannerChat } from "@/lib/api";

let messageSeed = 0;

function nextMessageId(prefix) {
  messageSeed += 1;
  return `${prefix}-${messageSeed}`;
}

function mergeConsecutiveMessages(messages) {
  const normalized = [];

  messages.forEach((message) => {
    if (!message || !["user", "assistant"].includes(message.role)) {
      return;
    }

    const content = typeof message.content === "string" ? message.content.trim() : "";
    if (!content) {
      return;
    }

    const previous = normalized[normalized.length - 1];
    if (previous && previous.role === message.role) {
      previous.content = `${previous.content}\n\n${content}`;
      return;
    }

    normalized.push({
      role: message.role,
      content
    });
  });

  if (normalized[0]?.role === "assistant") {
    normalized.shift();
  }

  return normalized;
}

function attachCompanionContext(messages, contextText) {
  const normalized = mergeConsecutiveMessages(messages);
  if (!contextText || !normalized.length) {
    return normalized;
  }

  const cloned = normalized.map((message) => ({ ...message }));
  const lastUserIndex = [...cloned].reverse().findIndex((item) => item.role === "user");
  if (lastUserIndex === -1) {
    return cloned;
  }

  const realIndex = cloned.length - 1 - lastUserIndex;
  cloned[realIndex] = {
    role: "user",
    content: `${cloned[realIndex].content}\n\n补充上下文：${contextText}`
  };

  return cloned;
}

const INTEREST_KEYWORDS = {
  历史文化: ["历史", "文化", "古迹", "人文", "遗址", "古建", "宋韵"],
  茶文化: ["茶", "龙井", "茶园", "茶文化", "喝茶", "茶馆", "采茶"],
  美食体验: ["美食", "吃", "小吃", "餐厅", "杭帮菜", "甜品", "夜宵"],
  拍照打卡: ["拍照", "打卡", "出片", "摄影", "机位", "拍片", "写真"],
  自然风光: ["自然", "风景", "西湖", "湿地", "徒步", "山水", "公园"],
  寺庙古建: ["寺", "庙", "佛", "灵隐", "法喜", "禅意", "古建"],
  亲子体验: ["亲子", "小朋友", "孩子", "家庭", "遛娃"],
  博物馆: ["博物馆", "展览", "馆藏", "美术馆", "非遗"]
};

const STYLE_KEYWORDS = {
  打卡拍照型: ["打卡", "拍照", "出片", "摄影", "机位", "写真"],
  深度文化型: ["文化", "历史", "深度", "人文", "古迹", "博物馆", "慢慢逛"],
  美食优先型: ["美食", "吃", "小吃", "餐厅", "探店", "夜宵"]
};

function parseChineseNumber(rawValue) {
  const mapping = {
    一: 1,
    二: 2,
    两: 2,
    三: 3,
    四: 4,
    五: 5,
    六: 6,
    七: 7,
    八: 8,
    九: 9,
    十: 10
  };
  const text = String(rawValue || "").trim();
  if (!text) return null;
  if (/^\d+$/.test(text)) return Number(text);
  if (mapping[text]) return mapping[text];
  if (text.length === 2 && text.endsWith("十") && mapping[text[0]]) {
    return mapping[text[0]] * 10;
  }
  if (text.length === 2 && text.startsWith("十") && mapping[text[1]]) {
    return 10 + mapping[text[1]];
  }
  if (text.length === 3 && text[1] === "十" && mapping[text[0]] && mapping[text[2]]) {
    return mapping[text[0]] * 10 + mapping[text[2]];
  }
  return null;
}

function extractDurationFromText(text) {
  const match = text.match(/([一二两三四五六七八九十\d]+)\s*(?:天|日)(?:游|行程)?/);
  if (match) return parseChineseNumber(match[1]);
  if (text.includes("周末")) return 2;
  return null;
}

function extractTravelersFromText(text) {
  const patterns = [
    /([一二两三四五六七八九十\d]+)\s*个?\s*人/,
    /共\s*([一二两三四五六七八九十\d]+)\s*人/,
    /同行(?:人数)?\s*([一二两三四五六七八九十\d]+)\s*人?/,
    /([一二两三四五六七八九十\d]+)\s*位/
  ];

  for (const pattern of patterns) {
    const match = text.match(pattern);
    if (match) return parseChineseNumber(match[1]);
  }

  const phrases = {
    独自: 1,
    一个人: 1,
    单人: 1,
    情侣: 2,
    两个人: 2,
    一家三口: 3,
    一家四口: 4
  };

  return Object.entries(phrases).find(([phrase]) => text.includes(phrase))?.[1] ?? null;
}

function normalizeBudgetRange(rawBudget) {
  const budget = { min: null, max: null, label: "" };
  if (typeof rawBudget === "number" && Number.isFinite(rawBudget) && rawBudget > 0) {
    rawBudget = { min: rawBudget, max: rawBudget };
  } else if (typeof rawBudget === "string" && rawBudget.trim()) {
    rawBudget = extractBudgetFromText(rawBudget.trim()) || { label: rawBudget.trim() };
  }

  if (!rawBudget || typeof rawBudget !== "object") {
    return budget;
  }

  for (const key of ["min", "max"]) {
    const value = rawBudget[key];
    const numeric = Number(value);
    budget[key] = Number.isFinite(numeric) && numeric > 0 ? Math.round(numeric) : null;
  }

  if (budget.min && budget.max && budget.min > budget.max) {
    [budget.min, budget.max] = [budget.max, budget.min];
  }

  let label = String(rawBudget.label || "").trim();
  if (!label) {
    if (budget.min && budget.max && budget.min === budget.max) {
      label = `${budget.min}元左右`;
    } else if (budget.min && budget.max) {
      label = `${budget.min}-${budget.max}元`;
    } else if (budget.max) {
      label = `${budget.max}元以内`;
    } else if (budget.min) {
      label = `${budget.min}元以上`;
    }
  }

  budget.label = label;
  return budget;
}

function extractBudgetFromText(text) {
  const normalized = String(text || "").trim().replace(/[，,、]/g, "");
  if (!normalized) return null;

  const rangeMatch = normalized.match(/(\d{2,5})\s*(?:元)?\s*(?:-|到|至|~|～)\s*(\d{2,5})\s*元?/);
  if (rangeMatch) {
    let min = Number(rangeMatch[1]);
    let max = Number(rangeMatch[2]);
    if (min > max) [min, max] = [max, min];
    return normalizeBudgetRange({ min, max });
  }

  const withinMatch = normalized.match(/(?:预算(?:想)?(?:控制在)?|花费|控制在|大概|大约)?\s*(\d{2,5})\s*元?\s*(?:以内|之内)/);
  if (withinMatch) {
    const max = Number(withinMatch[1]);
    return normalizeBudgetRange({ min: null, max });
  }

  const aroundMatch = normalized.match(/(?:预算(?:想)?(?:控制在)?|花费|控制在|大概|大约)?\s*(\d{2,5})\s*元?\s*(?:左右)/);
  if (aroundMatch) {
    const target = Number(aroundMatch[1]);
    return normalizeBudgetRange({ min: target, max: target });
  }

  const contextualSingleMatch = normalized.match(/(?:预算(?:想)?(?:控制在)?|花费|人均|预算为|预算是)\s*(\d{2,5})\s*元?(?!\s*(?:天|日|人|位))/);
  if (contextualSingleMatch) {
    const target = Number(contextualSingleMatch[1]);
    return normalizeBudgetRange({ min: target, max: target });
  }

  const suffixBudgetMatch = normalized.match(/(\d{2,5})\s*元?\s*预算/);
  if (suffixBudgetMatch) {
    const target = Number(suffixBudgetMatch[1]);
    return normalizeBudgetRange({ min: target, max: target });
  }

  const bareBudgetMatch = normalized.match(/^(\d{2,5})\s*元?(?:左右|预算)?$/);
  if (bareBudgetMatch) {
    const target = Number(bareBudgetMatch[1]);
    return normalizeBudgetRange({ min: target, max: target });
  }

  const singleMatch = normalized.match(/(?:预算|花费|人均)\s*(\d{2,5})\s*元?/);
  if (singleMatch) {
    const target = Number(singleMatch[1]);
    return normalizeBudgetRange({ min: target, max: target });
  }

  if (normalized.includes("穷游")) {
    return normalizeBudgetRange({ min: null, max: 500 });
  }

  return null;
}

function extractInterestsFromText(text) {
  const lowered = String(text || "").toLowerCase();
  return Object.entries(INTEREST_KEYWORDS)
    .filter(([, keywords]) => keywords.some((keyword) => lowered.includes(keyword.toLowerCase())))
    .map(([label]) => label);
}

function extractStyleFromText(text, interests) {
  const lowered = String(text || "").toLowerCase();
  for (const [label, keywords] of Object.entries(STYLE_KEYWORDS)) {
    if (keywords.some((keyword) => lowered.includes(keyword.toLowerCase()))) {
      return label;
    }
  }

  const interestSet = new Set(interests || []);
  if (interestSet.has("拍照打卡")) return "打卡拍照型";
  if (["历史文化", "茶文化", "寺庙古建", "博物馆"].some((item) => interestSet.has(item))) {
    return "深度文化型";
  }
  if (interestSet.has("美食体验")) return "美食优先型";
  return "";
}

function extractCityFromText(text) {
  if (String(text || "").includes("杭州")) {
    return {
      destination: "杭州",
      city: "杭州"
    };
  }
  return {};
}

function extractSpecialConstraints(text) {
  const hints = ["不想太累", "轻松一点", "带老人", "带小孩", "亲子", "不要爬山", "不要太赶"];
  return hints.filter((keyword) => String(text || "").includes(keyword)).join("；");
}

function extractProfileUpdatesFromText(text) {
  const content = String(text || "").trim();
  if (!content) return {};

  const interests = extractInterestsFromText(content);
  const updates = {
    ...extractCityFromText(content)
  };

  const duration = extractDurationFromText(content);
  if (duration) updates.duration = duration;

  const travelersCount = extractTravelersFromText(content);
  if (travelersCount) updates.travelersCount = travelersCount;

  if (interests.length) updates.interests = interests;

  const budgetRange = extractBudgetFromText(content);
  if (budgetRange) updates.budgetRange = budgetRange;

  const travelStyle = extractStyleFromText(content, interests);
  if (travelStyle) updates.travelStyle = travelStyle;

  const specialConstraints = extractSpecialConstraints(content);
  if (specialConstraints) updates.specialConstraints = specialConstraints;

  return updates;
}

function getMissingProfileFields(profile) {
  const budget = normalizeBudgetRange(profile?.budgetRange);
  const missing = [];

  if (!profile?.duration && !(profile?.startDate && profile?.endDate)) missing.push("duration");
  if (!profile?.travelersCount) missing.push("travelersCount");
  if (!Array.isArray(profile?.interests) || !profile.interests.length) missing.push("interests");
  if (!(budget.label || budget.min || budget.max)) missing.push("budgetRange");
  if (!profile?.travelStyle) missing.push("travelStyle");

  return missing;
}

const WELCOME_MESSAGE = {
  id: "welcome-message",
  role: "assistant",
  content:
    "你好，我是智游灵。你可以直接说一句旅行需求，我会先帮你整理想法，再同步路线、地图和景点关系。",
  reasoning: "",
  pending: false
};

// 这里故意保留模块级共享状态，让 /unified、/chat、/rag、/knowledge_graph
// 之间可以复用同一轮会话、路线和图谱结果，而不是路由切换就丢上下文。
const input = ref("");
const messages = ref([WELCOME_MESSAGE]);
const conversationHistory = ref([]);
const preferences = ref(null);
const routes = ref([]);
const graphData = ref({ nodes: [], links: [], categories: [] });
const city = ref("杭州");
const plannerLoading = ref(false);
const dataLoading = ref(false);
const lastError = ref("");
const companionContext = ref("");
const companionStop = ref("");
const travelProfile = ref({
  destination: "杭州",
  city: "杭州",
  startDate: "",
  endDate: "",
  duration: null,
  travelersCount: null,
  interests: [],
  budgetRange: {
    min: null,
    max: null,
    label: ""
  },
  travelStyle: "",
  specialConstraints: ""
});
const profileMissingFields = ref(["duration", "travelersCount", "interests", "budgetRange", "travelStyle"]);
const preTripPlanOptions = ref([]);
const preTripPlanningSummary = ref("");
const preTripPlanningStage = ref("collecting");
const selectedPlanOptionId = ref("");

const flattenedStops = computed(() =>
  routes.value.flatMap((dayRoute, dayIndex) =>
    (dayRoute || []).map((poi, stopIndex) => ({
      ...poi,
      dayIndex,
      stopIndex
    }))
  )
);

async function refreshUnifiedData(prompt) {
  dataLoading.value = true;

  try {
    const extracted = await extractPreferences(prompt);
    const safePreferences = {
      theme: extracted?.theme || "文化体验",
      days: Number(extracted?.days) || 1,
      energy: extracted?.energy || "中等"
    };
    preferences.value = safePreferences;

    const unified = await fetchUnifiedData(safePreferences);
    routes.value = unified?.routes || [];
    graphData.value = unified?.graph_data || { nodes: [], links: [], categories: [] };
    city.value = unified?.city || city.value;
  } finally {
    dataLoading.value = false;
  }
}

function mergeTravelProfile(profile) {
  const current = travelProfile.value || {};
  const currentBudget = normalizeBudgetRange(current.budgetRange);
  const incomingBudget = normalizeBudgetRange(profile?.budgetRange);
  const mergedInterests = Array.from(
    new Set([...(current.interests || []), ...((profile?.interests || []).filter(Boolean))])
  );

  travelProfile.value = {
    destination: profile?.destination || current.destination || "杭州",
    city: profile?.city || current.city || "杭州",
    startDate: profile?.startDate || current.startDate || "",
    endDate: profile?.endDate || current.endDate || "",
    duration: profile?.duration || current.duration || null,
    travelersCount: profile?.travelersCount || current.travelersCount || null,
    interests: mergedInterests,
    budgetRange:
      incomingBudget.label || incomingBudget.min || incomingBudget.max
        ? incomingBudget
        : currentBudget,
    travelStyle: profile?.travelStyle || current.travelStyle || "",
    specialConstraints: profile?.specialConstraints || current.specialConstraints || ""
  };
}

function shouldUsePreTripPlanning() {
  return preTripPlanningStage.value !== "completed";
}

async function handlePreTripPlanning(trimmed, assistantMessage) {
  const planningResponse = await fetchPreTripPlan({
    prompt: trimmed,
    profile: travelProfile.value
  });

  mergeTravelProfile(planningResponse?.profile || {});
  profileMissingFields.value = Array.isArray(planningResponse?.missing_fields)
    ? planningResponse.missing_fields
    : [];
  preTripPlanOptions.value = Array.isArray(planningResponse?.plan_options)
    ? planningResponse.plan_options
    : [];
  preTripPlanningSummary.value = planningResponse?.planning_summary || planningResponse?.assistant_message || "";
  preTripPlanningStage.value = planningResponse?.status || "collecting";

  if (
    selectedPlanOptionId.value &&
    !preTripPlanOptions.value.some((option) => option.optionId === selectedPlanOptionId.value)
  ) {
    selectedPlanOptionId.value = "";
  }

  assistantMessage.pending = false;
  assistantMessage.content =
    planningResponse?.assistant_message ||
    "我已经收到你的行前规划信息，继续补充一点细节就能生成多套方案。";

  conversationHistory.value.push({
    role: "assistant",
    content: assistantMessage.content
  });

  return true;
}

async function sendMessage(rawText) {
  const trimmed = String(rawText || "").trim();
  if (!trimmed || plannerLoading.value) {
    return;
  }

  const optimisticProfileUpdates = extractProfileUpdatesFromText(trimmed);
  if (Object.keys(optimisticProfileUpdates).length) {
    mergeTravelProfile(optimisticProfileUpdates);
    profileMissingFields.value = getMissingProfileFields(travelProfile.value);
  }

  plannerLoading.value = true;
  lastError.value = "";

  const userMessage = reactive({
    id: nextMessageId("user"),
    role: "user",
    content: trimmed,
    reasoning: "",
    pending: false
  });

  const assistantMessage = reactive({
    id: nextMessageId("assistant"),
    role: "assistant",
    content: "",
    reasoning: "",
    pending: true
  });

  messages.value.push(userMessage, assistantMessage);
  conversationHistory.value.push({
    role: "user",
    content: trimmed
  });
  input.value = "";

  const requestMessages = attachCompanionContext(
    conversationHistory.value,
    companionContext.value
      ? `${companionStop.value ? `当前景点：${companionStop.value}。` : ""}${companionContext.value}`
      : ""
  );

  if (shouldUsePreTripPlanning()) {
    try {
      await handlePreTripPlanning(trimmed, assistantMessage);
      plannerLoading.value = false;
      return;
    } catch (error) {
      console.error("pretrip planning fallback to chat", error);
      assistantMessage.content = "";
      assistantMessage.reasoning = "";
    }
  }

  try {
    await streamPlannerChat(
      {
        prompt: trimmed,
        messages: requestMessages
      },
      {
        onReasoning(chunk) {
          assistantMessage.reasoning += chunk;
        },
        onContent(chunk) {
          assistantMessage.content += chunk;
        },
        onEnd() {
          assistantMessage.pending = false;
        }
      }
    );

    assistantMessage.pending = false;
    assistantMessage.content =
      assistantMessage.content.trim() || "这轮回答已经生成完成，但内容为空，请换个表达方式再试一次。";

    conversationHistory.value.push({
      role: "assistant",
      content: assistantMessage.content
    });
  } catch (error) {
    assistantMessage.pending = false;
    const last = conversationHistory.value[conversationHistory.value.length - 1];
    if (last?.role === "user" && last.content === trimmed) {
      conversationHistory.value.pop();
    }

    messages.value = messages.value.filter(
      (message) => message.id !== userMessage.id && message.id !== assistantMessage.id
    );
    lastError.value = error instanceof Error ? error.message : "对话请求失败，请稍后再试。";
    plannerLoading.value = false;
    return;
  }

  plannerLoading.value = false;

  if (selectedPlanOptionId.value) {
    return;
  }

  try {
    await refreshUnifiedData(trimmed);
  } catch (error) {
    console.error("refreshUnifiedData failed", error);
    lastError.value = "路线/图谱同步失败，请稍后重试。";
  }
}

function applyQuickPrompt(prompt) {
  return sendMessage(prompt);
}

function selectPreTripPlanOption(optionId) {
  const targetOption = preTripPlanOptions.value.find((option) => option.optionId === optionId);
  if (!targetOption) {
    return;
  }

  selectedPlanOptionId.value = optionId;
  preTripPlanningStage.value = "completed";
  preTripPlanningSummary.value = `已切换到「${targetOption.title}」，地图、路线和知识图谱会按这套方案同步。`;
  preferences.value = targetOption.preferences || preferences.value;
  routes.value = targetOption.routes || [];
  graphData.value = targetOption.graphData || { nodes: [], links: [], categories: [] };
  city.value = travelProfile.value.city || city.value;
  lastError.value = "";
}

function updateCompanionContext(payload) {
  companionContext.value = payload?.summary || "";
  companionStop.value = payload?.stopName || "";
}

export function useUnifiedDashboard() {
  return {
    input,
    messages,
    preferences,
    routes,
    graphData,
    city,
    plannerLoading,
    dataLoading,
    lastError,
    flattenedStops,
    companionContext,
    companionStop,
    travelProfile,
    profileMissingFields,
    preTripPlanOptions,
    preTripPlanningSummary,
    preTripPlanningStage,
    selectedPlanOptionId,
    sendMessage,
    applyQuickPrompt,
    selectPreTripPlanOption,
    updateCompanionContext
  };
}

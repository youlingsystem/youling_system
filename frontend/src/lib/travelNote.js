export const TRAVEL_NOTE_STYLE_OPTIONS = [
  { value: "diary", label: "清新日记风", accent: "from-emerald-500 to-cyan-500" },
  { value: "guide", label: "攻略分享风", accent: "from-blue-600 to-cyan-500" },
  { value: "xhs", label: "小红书种草风", accent: "from-rose-500 to-pink-500" },
  { value: "documentary", label: "旅行纪实风", accent: "from-slate-700 to-slate-500" }
];

const DESTINATION_NOTE_LIBRARY = [
  {
    keys: ["灵隐", "lingyin"],
    foods: [
      { title: "寺前素面", desc: "适合逛完主轴后快速恢复体力。", rating: "4.6" },
      { title: "山林茶席", desc: "适合放慢节奏，顺手整理刚刚看到的内容。", rating: "4.7" }
    ],
    photos: [
      { title: "飞来峰石刻位", desc: "适合把石刻、山体纹理和雨后氛围放在同一张照片里。", bestTime: "上午柔光" },
      { title: "山门纵深位", desc: "适合拍建筑中轴和行进感。", bestTime: "下午偏晚" }
    ]
  },
  {
    keys: ["西湖", "望山桥", "卖鱼桥"],
    foods: [
      { title: "湖畔杭帮菜", desc: "适合第一站或收尾时补一顿稳妥的杭州味道。", rating: "4.5" },
      { title: "湖边茶点", desc: "轻量停留，不会打断慢游节奏。", rating: "4.6" }
    ],
    photos: [
      { title: "桥面逆光位", desc: "适合拍水面反光和桥梁结构。", bestTime: "日落前后" },
      { title: "湖岸留白位", desc: "适合做人物氛围照。", bestTime: "清晨或傍晚" }
    ]
  },
  {
    keys: ["龙井", "茶"],
    foods: [
      { title: "茶园农家菜", desc: "适合顺路吃龙井虾仁或本地家常菜。", rating: "4.7" },
      { title: "村口茶咖", desc: "适合休息和继续聊茶园体验。", rating: "4.6" }
    ],
    photos: [
      { title: "茶垄斜坡位", desc: "适合拍层层递进的茶园纹理。", bestTime: "上午或雨后" },
      { title: "村口高点位", desc: "适合离场前回望整体茶园景观。", bestTime: "傍晚柔光" }
    ]
  }
];

function matchLibraryByStopName(name) {
  const text = String(name || "").toLowerCase();
  return DESTINATION_NOTE_LIBRARY.find((item) =>
    item.keys.some((key) => text.includes(String(key).toLowerCase()))
  );
}

function parseDraftLines(rawText, titleKey) {
  return String(rawText || "")
    .split(/\r?\n/)
    .map((line) => line.replace(/^[\-\*\d\.\s]+/, "").trim())
    .filter(Boolean)
    .map((line) => {
      const matched = line.match(/^([^：:]+)[：:]\s*(.+)$/);
      if (matched) {
        return {
          [titleKey]: matched[1].trim(),
          note: matched[2].trim()
        };
      }

      return {
        [titleKey]: line,
        note: ""
      };
    });
}

export function collectTravelNoteMaterials({
  city,
  travelProfile,
  preferences,
  routes,
  messages,
  companionContext,
  companionStop,
  userId,
  experienceDraft
}) {
  const normalizedRoutes = (routes || []).map((dayRoute) =>
    (dayRoute || []).map((poi) => ({
      id: poi?.id,
      name: poi?.name || "未命名景点",
      description:
        poi?.description ||
        poi?.cultural_description ||
        poi?.historical_significance ||
        "",
      category: poi?.category || poi?.category_type || ""
    }))
  );

  const foodRecords = [];
  const photoSpots = [];

  normalizedRoutes.forEach((dayRoute) => {
    dayRoute.forEach((stop) => {
      const matched = matchLibraryByStopName(stop.name);
      if (!matched) return;

      matched.foods.forEach((item) => {
        foodRecords.push({
          ...item,
          stopName: stop.name
        });
      });

      matched.photos.forEach((item) => {
        photoSpots.push({
          ...item,
          stopName: stop.name
        });
      });
    });
  });

  const normalizedMessages = (messages || [])
    .filter((message) => ["user", "assistant"].includes(message?.role))
    .map((message) => ({
      role: message.role,
      content: String(message.content || "").trim()
    }))
    .filter((message) => message.content);

  const recommendations = [];
  if (companionStop && companionContext) {
    recommendations.push(`到达 ${companionStop} 时的伴游摘要：${companionContext}`);
  }

  const experience = experienceDraft || {};
  const overview = [experience.uploadedText, experience.overview].filter(Boolean).join("\n\n").trim();
  const extraNotes = String(experience.extraNotes || "").trim();
  const scenicSpots = parseDraftLines(experience.scenicSpotsText, "name");
  const foodNotes = parseDraftLines(experience.foodNotesText, "title");
  const photoNotes = parseDraftLines(experience.photoNotesText, "title");

  return {
    userId: String(userId || "").trim(),
    city: city || travelProfile?.city || "杭州",
    destination: travelProfile?.destination || city || "杭州",
    travelProfile,
    preferences,
    routes: normalizedRoutes,
    messages: normalizedMessages,
    foodRecords,
    photoSpots,
    recommendations,
    experienceContent: {
      overview,
      extraNotes,
      uploadedText: String(experience.uploadedText || "").trim(),
      uploadedSource: String(experience.uploadedSource || "").trim(),
      scenicSpots,
      foodNotes,
      photoNotes
    }
  };
}

export function buildTravelNoteMarkdown(draft) {
  const lines = [`# ${draft.title}`, ""];

  if (draft.summary?.trim()) {
    lines.push(draft.summary.trim(), "");
  }

  (draft.sections || []).forEach((section) => {
    const heading = String(section.heading || "").trim();
    const body = String(section.body || "").trim();
    if (heading) {
      lines.push(`## ${heading}`);
    }
    if (body) {
      lines.push(body);
    }
    lines.push("");
  });

  if (draft.tags?.length) {
    lines.push("## 关键词");
    lines.push(draft.tags.map((tag) => `#${tag}`).join(" "));
    lines.push("");
  }

  return lines.join("\n").trim();
}

export function createEmptyNoteSection() {
  return {
    id: `note-section-${Date.now()}-${Math.random().toString(16).slice(2, 8)}`,
    heading: "新的段落标题",
    body: "在这里补充新的旅行内容。"
  };
}

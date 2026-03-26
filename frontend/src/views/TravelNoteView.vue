<script setup>
import { computed, reactive, ref, watch } from "vue";
import AppShell from "@/layouts/AppShell.vue";
import { useUnifiedDashboard } from "@/composables/useUnifiedDashboard";
import { fetchTravelNoteDraft } from "@/lib/api";
import {
  buildTravelNoteMarkdown,
  collectTravelNoteMaterials,
  createEmptyNoteSection,
  TRAVEL_NOTE_STYLE_OPTIONS
} from "@/lib/travelNote";

const {
  city,
  preferences,
  routes,
  messages,
  travelProfile,
  companionContext,
  companionStop
} = useUnifiedDashboard();

const noteLoading = ref(false);
const noteError = ref("");
const noteSummary = ref("");
const draftsByStyle = ref({});
const selectedStyle = ref("diary");
const activeDraft = ref(null);
const copyState = ref("");
const tripContext = ref("");
const selectedMemories = ref([]);
const uploadState = ref("");
const experienceDraft = reactive({
  userId: "",
  overview: "",
  scenicSpotsText: "",
  foodNotesText: "",
  photoNotesText: "",
  extraNotes: "",
  uploadedText: "",
  uploadedSource: ""
});

const styleMeta = computed(
  () => TRAVEL_NOTE_STYLE_OPTIONS.find((item) => item.value === selectedStyle.value) || TRAVEL_NOTE_STYLE_OPTIONS[0]
);

const hasTripMaterials = computed(
  () =>
    routes.value.length > 0 ||
    messages.value.some(
      (message) =>
        message.id !== "welcome-message" && (message.role === "assistant" || message.role === "user")
    ) ||
    Boolean(
      experienceDraft.overview ||
        experienceDraft.scenicSpotsText ||
        experienceDraft.foodNotesText ||
        experienceDraft.photoNotesText ||
        experienceDraft.extraNotes ||
        experienceDraft.uploadedText
    )
);

const draftList = computed(() =>
  TRAVEL_NOTE_STYLE_OPTIONS.map((item) => ({
    ...item,
    draft: draftsByStyle.value[item.value] || null
  }))
);

const previewMarkdown = computed(() =>
  activeDraft.value ? buildTravelNoteMarkdown(activeDraft.value) : ""
);

function cloneDraft(draft) {
  return JSON.parse(JSON.stringify(draft));
}

function buildMaterialsPayload() {
  return collectTravelNoteMaterials({
    city: city.value,
    travelProfile: travelProfile.value,
    preferences: preferences.value,
    routes: routes.value,
    messages: messages.value,
    companionContext: companionContext.value,
    companionStop: companionStop.value,
    userId: experienceDraft.userId,
    experienceDraft
  });
}

function applyUploadedPayload(payload, sourceLabel) {
  if (!payload || typeof payload !== "object") {
    return;
  }

  const scenicItems = payload.scenicSpots || payload.scenic_spots || [];
  const foodItems = payload.foodNotes || payload.foods || [];
  const photoItems = payload.photoNotes || payload.photo_moments || [];

  if (!experienceDraft.overview) {
    experienceDraft.overview = String(payload.overview || payload.summary || payload.content || "").trim();
  }
  if (!experienceDraft.extraNotes) {
    experienceDraft.extraNotes = String(payload.extraNotes || payload.extra_notes || "").trim();
  }

  if (!experienceDraft.scenicSpotsText && Array.isArray(scenicItems)) {
    experienceDraft.scenicSpotsText = scenicItems
      .map((item) =>
        typeof item === "string"
          ? item
          : `${item.name || item.title || ""}${item.note ? `：${item.note}` : ""}`
      )
      .filter(Boolean)
      .join("\n");
  }

  if (!experienceDraft.foodNotesText && Array.isArray(foodItems)) {
    experienceDraft.foodNotesText = foodItems
      .map((item) =>
        typeof item === "string"
          ? item
          : `${item.title || item.name || ""}${item.note ? `：${item.note}` : ""}`
      )
      .filter(Boolean)
      .join("\n");
  }

  if (!experienceDraft.photoNotesText && Array.isArray(photoItems)) {
    experienceDraft.photoNotesText = photoItems
      .map((item) =>
        typeof item === "string"
          ? item
          : `${item.title || item.name || ""}${item.note ? `：${item.note}` : ""}`
      )
      .filter(Boolean)
      .join("\n");
  }

  experienceDraft.uploadedSource = sourceLabel;
}

async function handleExperienceFileChange(event) {
  const file = event.target.files?.[0];
  uploadState.value = "";
  if (!file) return;

  try {
    const text = await file.text();
    experienceDraft.uploadedText = text.trim();
    experienceDraft.uploadedSource = file.name;

    if (file.name.toLowerCase().endsWith(".json")) {
      try {
        const parsed = JSON.parse(text);
        applyUploadedPayload(parsed, file.name);
        uploadState.value = `已导入 ${file.name}`;
        return;
      } catch {
        // JSON 解析失败时，继续按普通文本处理
      }
    }

    if (!experienceDraft.overview) {
      experienceDraft.overview = text.trim();
    }
    uploadState.value = `已读取 ${file.name}`;
  } catch {
    uploadState.value = "读取文件失败，请重试。";
  } finally {
    event.target.value = "";
  }
}

async function generateTravelNotes() {
  noteLoading.value = true;
  noteError.value = "";
  copyState.value = "";
  tripContext.value = "";
  selectedMemories.value = [];

  try {
    const response = await fetchTravelNoteDraft(buildMaterialsPayload());
    const nextDrafts = {};

    (response.drafts || []).forEach((draft) => {
      nextDrafts[draft.style] = draft;
    });

    draftsByStyle.value = nextDrafts;
    noteSummary.value = response.summary || "已完成游记草稿整理。";
    tripContext.value = response.trip_context || "";
    selectedMemories.value = Array.isArray(response.selected_memory) ? response.selected_memory : [];

    if (!nextDrafts[selectedStyle.value]) {
      selectedStyle.value = Object.keys(nextDrafts)[0] || "diary";
    }

    activeDraft.value = nextDrafts[selectedStyle.value] ? cloneDraft(nextDrafts[selectedStyle.value]) : null;
  } catch (error) {
    noteError.value = error instanceof Error ? error.message : "游记生成失败，请稍后再试。";
  } finally {
    noteLoading.value = false;
  }
}

function syncActiveDraftToStore() {
  if (!activeDraft.value?.style) return;
  draftsByStyle.value = {
    ...draftsByStyle.value,
    [activeDraft.value.style]: cloneDraft(activeDraft.value)
  };
}

watch(selectedStyle, (style) => {
  const target = draftsByStyle.value[style];
  activeDraft.value = target ? cloneDraft(target) : null;
});

watch(
  activeDraft,
  () => {
    syncActiveDraftToStore();
  },
  { deep: true }
);

function addSection() {
  if (!activeDraft.value) return;
  activeDraft.value.sections.push(createEmptyNoteSection());
}

function removeSection(sectionId) {
  if (!activeDraft.value) return;
  activeDraft.value.sections = activeDraft.value.sections.filter((section) => section.id !== sectionId);
}

async function copyMarkdown() {
  if (!previewMarkdown.value) return;
  try {
    await navigator.clipboard.writeText(previewMarkdown.value);
    copyState.value = "已复制 Markdown";
  } catch {
    copyState.value = "复制失败，请手动复制";
  }
}

function downloadMarkdown() {
  if (!activeDraft.value) return;
  const blob = new Blob([previewMarkdown.value], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${activeDraft.value.title || "travel-note"}.md`;
  link.click();
  URL.revokeObjectURL(url);
}

function downloadJson() {
  if (!activeDraft.value) return;
  const payload = JSON.stringify(
    {
      ...(activeDraft.value.export_json || activeDraft.value),
      style: activeDraft.value.style,
      styleLabel: activeDraft.value.styleLabel,
      title: activeDraft.value.title,
      summary: activeDraft.value.summary,
      sections: activeDraft.value.sections,
      tags: activeDraft.value.tags,
      scenic_spots: activeDraft.value.scenic_spots || [],
      foods: activeDraft.value.foods || [],
      photo_moments: activeDraft.value.photo_moments || [],
      editable_markdown: previewMarkdown.value,
      markdown: previewMarkdown.value
    },
    null,
    2
  );
  const blob = new Blob([payload], { type: "application/json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${activeDraft.value.title || "travel-note"}.json`;
  link.click();
  URL.revokeObjectURL(url);
}
</script>

<template>
  <AppShell
    eyebrow="旅行后整理"
    title="把这次旅程整理成一篇可以继续修改的游记。"
    description="系统会结合本次路线、聊天记录、途中建议和推荐点位，先生成不同风格的游记草稿。你可以切换风格、继续改写，再导出成 Markdown 或 JSON。"
  >
    <template #heroAside>
      <div class="grid gap-3 sm:grid-cols-2">
        <article class="rounded-[24px] border border-white/80 bg-white/80 px-5 py-4">
          <p class="text-xs uppercase tracking-[0.22em] text-slate-400">支持风格</p>
          <p class="mt-2 text-sm font-semibold text-slate-900">清新日记 / 攻略分享 / 小红书 / 旅行纪实</p>
        </article>
        <article class="rounded-[24px] border border-white/80 bg-white/80 px-5 py-4">
          <p class="text-xs uppercase tracking-[0.22em] text-slate-400">素材来源</p>
          <p class="mt-2 text-sm font-semibold text-slate-900">路线、对话、途中建议，以及你补充的旅行体验</p>
        </article>
      </div>
    </template>

    <section class="grid gap-6 xl:grid-cols-[360px_minmax(0,0.9fr)_minmax(0,1.1fr)]">
      <aside class="glass-panel px-6 py-6">
        <div class="flex items-center justify-between gap-3">
          <div>
            <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">整理入口</p>
            <h2 class="mt-1 text-lg font-semibold text-slate-900">生成游记草稿</h2>
          </div>
        </div>

        <div class="mt-5 rounded-[24px] border border-white/70 bg-white/80 px-4 py-4 text-sm leading-7 text-slate-600">
          <p>当前会整合这些信息：</p>
          <ul class="mt-3 space-y-2 text-sm text-slate-600">
            <li>路线和景点顺序</li>
            <li>对话记录里的需求与回答</li>
            <li>途中建议和到站伴游摘要</li>
            <li>顺路美食与拍照点素材</li>
            <li>你上传或粘贴的旅行体验内容</li>
          </ul>
        </div>

        <div class="mt-5 rounded-[24px] border border-white/70 bg-white/80 px-4 py-4">
          <p class="text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">体验补充</p>
          <div class="mt-4 space-y-4">
            <label class="block">
              <span class="mb-2 block text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">用户 ID（可选）</span>
              <input
                v-model="experienceDraft.userId"
                type="text"
                placeholder="例如 demo-user，用于 summarize_trip 召回"
                class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none transition focus:border-blue-300"
              />
            </label>

            <label class="block">
              <span class="mb-2 block text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">导入体验文件（txt / md / json）</span>
              <input
                type="file"
                accept=".txt,.md,.json"
                class="block w-full rounded-2xl border border-dashed border-slate-300 bg-slate-50/80 px-4 py-3 text-sm text-slate-500"
                @change="handleExperienceFileChange"
              />
            </label>

            <p v-if="uploadState" class="text-sm leading-6 text-cyan-700">{{ uploadState }}</p>

            <label class="block">
              <span class="mb-2 block text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">整体体验</span>
              <textarea
                v-model="experienceDraft.overview"
                rows="4"
                placeholder="可以粘贴整段旅行感受，或者概括这次旅程最想留下来的内容。"
                class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm leading-7 outline-none transition focus:border-blue-300"
              ></textarea>
            </label>

            <label class="block">
              <span class="mb-2 block text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">景点体验</span>
              <textarea
                v-model="experienceDraft.scenicSpotsText"
                rows="4"
                placeholder="每行一个，支持“景点：感受”格式，例如：西湖：傍晚的风和光线都很舒服。"
                class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm leading-7 outline-none transition focus:border-blue-300"
              ></textarea>
            </label>

            <label class="block">
              <span class="mb-2 block text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">美食体验</span>
              <textarea
                v-model="experienceDraft.foodNotesText"
                rows="3"
                placeholder="每行一个，支持“店名/菜名：印象”格式。"
                class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm leading-7 outline-none transition focus:border-blue-300"
              ></textarea>
            </label>

            <label class="block">
              <span class="mb-2 block text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">拍照时刻</span>
              <textarea
                v-model="experienceDraft.photoNotesText"
                rows="3"
                placeholder="每行一个，支持“地点：画面”格式，例如：断桥：逆光和湖面反光很出片。"
                class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm leading-7 outline-none transition focus:border-blue-300"
              ></textarea>
            </label>

            <label class="block">
              <span class="mb-2 block text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">补充备注</span>
              <textarea
                v-model="experienceDraft.extraNotes"
                rows="3"
                placeholder="例如：这次更想突出亲子感受、想保留雨天体验、想弱化打卡感。"
                class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm leading-7 outline-none transition focus:border-blue-300"
              ></textarea>
            </label>
          </div>
        </div>

        <button
          type="button"
          class="mt-5 inline-flex w-full items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-blue-600 to-cyan-500 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-blue-500/20 transition hover:-translate-y-0.5 disabled:opacity-70"
          :disabled="noteLoading || !hasTripMaterials"
          @click="generateTravelNotes"
        >
          <i :class="noteLoading ? 'bi bi-arrow-repeat animate-spin' : 'bi bi-journal-richtext'"></i>
          {{ noteLoading ? "整理中" : "生成 4 种风格草稿" }}
        </button>

        <p v-if="noteSummary" class="mt-4 text-sm leading-7 text-cyan-800">{{ noteSummary }}</p>
        <p v-if="noteError" class="mt-4 text-sm leading-7 text-rose-600">{{ noteError }}</p>
        <p v-if="!hasTripMaterials" class="mt-4 text-sm leading-7 text-slate-500">先生成一条路线、完成几轮对话，或补充你的旅行体验内容，这里才有足够素材整理游记。</p>

        <div v-if="tripContext" class="mt-5 rounded-[24px] border border-cyan-100 bg-cyan-50/90 px-4 py-4 text-sm leading-7 text-cyan-900">
          <p class="text-xs font-semibold uppercase tracking-[0.22em] text-cyan-700">summarize_trip 上下文</p>
          <p class="mt-2">{{ tripContext }}</p>
          <ul v-if="selectedMemories.length" class="mt-3 space-y-2 text-xs leading-6 text-cyan-800">
            <li v-for="memory in selectedMemories.slice(0, 3)" :key="memory.id">
              [{{ memory.source || "memory" }}] {{ memory.content }}
            </li>
          </ul>
        </div>

        <div class="mt-6 space-y-3">
          <button
            v-for="item in draftList"
            :key="item.value"
            type="button"
            class="w-full rounded-[22px] border px-4 py-4 text-left transition"
            :class="
              selectedStyle === item.value
                ? 'border-transparent bg-slate-900 text-white shadow-lg shadow-slate-900/10'
                : 'border-white/70 bg-white/75 text-slate-700'
            "
            :disabled="!item.draft"
            @click="selectedStyle = item.value"
          >
            <p class="text-sm font-semibold">{{ item.label }}</p>
            <p class="mt-2 text-xs leading-6" :class="selectedStyle === item.value ? 'text-slate-200' : 'text-slate-500'">
              {{ item.draft ? item.draft.summary : "生成后可编辑这套风格草稿" }}
            </p>
          </button>
        </div>
      </aside>

      <section class="glass-panel px-6 py-6">
        <div class="flex items-center justify-between gap-3">
          <div>
            <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">编辑内容</p>
            <h2 class="mt-1 text-lg font-semibold text-slate-900">可继续修改标题、摘要和段落</h2>
          </div>
          <div class="flex flex-wrap gap-2">
            <button
              type="button"
              class="rounded-full border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-600"
              :disabled="!activeDraft"
              @click="copyMarkdown"
            >
              复制文本
            </button>
            <button
              type="button"
              class="rounded-full border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-600"
              :disabled="!activeDraft"
              @click="downloadMarkdown"
            >
              导出 Markdown
            </button>
            <button
              type="button"
              class="rounded-full border border-slate-200 bg-white px-4 py-2 text-sm font-medium text-slate-600"
              :disabled="!activeDraft"
              @click="downloadJson"
            >
              导出 JSON
            </button>
          </div>
        </div>

        <p v-if="copyState" class="mt-3 text-sm text-cyan-700">{{ copyState }}</p>

        <div v-if="activeDraft" class="mt-5 space-y-5">
          <label class="block">
            <span class="mb-2 block text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">标题</span>
            <input
              v-model="activeDraft.title"
              type="text"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none transition focus:border-blue-300"
            />
          </label>

          <label class="block">
            <span class="mb-2 block text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">摘要</span>
            <textarea
              v-model="activeDraft.summary"
              rows="4"
              class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm leading-7 outline-none transition focus:border-blue-300"
            ></textarea>
          </label>

          <div class="space-y-4">
            <div
              v-for="(section, index) in activeDraft.sections"
              :key="section.id"
              class="rounded-[24px] border border-white/70 bg-white/85 p-4"
            >
              <div class="flex items-center justify-between gap-3">
                <p class="text-sm font-semibold text-slate-900">段落 {{ index + 1 }}</p>
                <button
                  type="button"
                  class="rounded-full border border-slate-200 bg-white px-3 py-1 text-xs font-semibold text-slate-500"
                  @click="removeSection(section.id)"
                >
                  删除
                </button>
              </div>

              <input
                v-model="section.heading"
                type="text"
                class="mt-4 w-full rounded-2xl border border-slate-200 bg-slate-50/80 px-4 py-3 text-sm outline-none transition focus:border-blue-300 focus:bg-white"
              />
              <textarea
                v-model="section.body"
                rows="6"
                class="mt-4 w-full rounded-2xl border border-slate-200 bg-slate-50/80 px-4 py-3 text-sm leading-7 outline-none transition focus:border-blue-300 focus:bg-white"
              ></textarea>
            </div>
          </div>

          <button
            type="button"
            class="rounded-2xl border border-dashed border-slate-300 bg-white px-5 py-3 text-sm font-semibold text-slate-600"
            @click="addSection"
          >
            新增段落
          </button>
        </div>

        <div v-else class="mt-5 rounded-[24px] border border-dashed border-slate-200 bg-white/70 px-5 py-8 text-sm leading-7 text-slate-500">
          先点左侧“生成 4 种风格草稿”，这里就会出现可编辑内容。
        </div>
      </section>

      <section class="glass-panel px-6 py-6">
        <div class="flex items-center justify-between gap-3">
          <div>
            <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">预览效果</p>
            <h2 class="mt-1 text-lg font-semibold text-slate-900">先看最终会呈现成什么样</h2>
          </div>
          <div
            class="rounded-full px-4 py-2 text-xs font-semibold text-white"
            :class="`bg-gradient-to-r ${styleMeta.accent}`"
          >
            {{ styleMeta.label }}
          </div>
        </div>

        <div v-if="activeDraft" class="mt-5 rounded-[28px] border border-white/70 bg-white/80 p-6">
          <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">{{ styleMeta.label }}</p>
          <h2 class="mt-2 text-3xl font-semibold tracking-[-0.03em] text-slate-950">{{ activeDraft.title }}</h2>
          <p class="mt-4 text-[15px] leading-8 text-slate-600">{{ activeDraft.summary }}</p>

          <div class="mt-5 flex flex-wrap gap-2">
            <span
              v-for="tag in activeDraft.tags"
              :key="tag"
              class="rounded-full bg-slate-100 px-3 py-1 text-xs font-semibold text-slate-500"
            >
              #{{ tag }}
            </span>
          </div>

          <div class="mt-6 grid gap-4 md:grid-cols-3">
            <article class="rounded-[24px] border border-slate-200 bg-white/90 px-5 py-5">
              <p class="text-sm font-semibold text-slate-900">景点整理</p>
              <ul class="mt-3 space-y-2 text-sm leading-6 text-slate-600">
                <li v-for="item in activeDraft.scenic_spots || []" :key="item.name">
                  <span class="font-medium text-slate-800">{{ item.name }}</span>
                  <span v-if="item.note">：{{ item.note }}</span>
                </li>
                <li v-if="!(activeDraft.scenic_spots || []).length">暂无单独景点整理</li>
              </ul>
            </article>

            <article class="rounded-[24px] border border-slate-200 bg-white/90 px-5 py-5">
              <p class="text-sm font-semibold text-slate-900">美食整理</p>
              <ul class="mt-3 space-y-2 text-sm leading-6 text-slate-600">
                <li v-for="item in activeDraft.foods || []" :key="item.title">
                  <span class="font-medium text-slate-800">{{ item.title }}</span>
                  <span v-if="item.note">：{{ item.note }}</span>
                </li>
                <li v-if="!(activeDraft.foods || []).length">暂无单独美食整理</li>
              </ul>
            </article>

            <article class="rounded-[24px] border border-slate-200 bg-white/90 px-5 py-5">
              <p class="text-sm font-semibold text-slate-900">拍照整理</p>
              <ul class="mt-3 space-y-2 text-sm leading-6 text-slate-600">
                <li v-for="item in activeDraft.photo_moments || []" :key="item.title">
                  <span class="font-medium text-slate-800">{{ item.title }}</span>
                  <span v-if="item.note">：{{ item.note }}</span>
                </li>
                <li v-if="!(activeDraft.photo_moments || []).length">暂无单独拍照整理</li>
              </ul>
            </article>
          </div>

          <article
            v-for="section in activeDraft.sections"
            :key="section.id"
            class="mt-6 rounded-[24px] border border-slate-200 bg-white/90 px-5 py-5"
          >
            <h3 class="text-lg font-semibold text-slate-900">{{ section.heading }}</h3>
            <p class="mt-3 whitespace-pre-wrap text-[15px] leading-8 text-slate-600">{{ section.body }}</p>
          </article>

          <div class="mt-6 rounded-[24px] border border-slate-200 bg-slate-50/80 px-5 py-5">
            <p class="text-sm font-semibold text-slate-900">Markdown 预览</p>
            <pre class="panel-scrollbar mt-3 max-h-[280px] overflow-auto whitespace-pre-wrap text-sm leading-7 text-slate-600">{{ previewMarkdown }}</pre>
          </div>
        </div>

        <div v-else class="mt-5 rounded-[24px] border border-dashed border-slate-200 bg-white/70 px-5 py-8 text-sm leading-7 text-slate-500">
          生成草稿后，这里会展示最终的游记效果预览。
        </div>
      </section>
    </section>
  </AppShell>
</template>

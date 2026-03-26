<script setup>
import { computed } from "vue";

const props = defineProps({
  profile: {
    type: Object,
    default: () => ({})
  },
  missingFields: {
    type: Array,
    default: () => []
  },
  planningStage: {
    type: String,
    default: "collecting"
  },
  planningSummary: {
    type: String,
    default: ""
  },
  planOptions: {
    type: Array,
    default: () => []
  },
  selectedOptionId: {
    type: String,
    default: ""
  }
});

const emit = defineEmits(["select-option"]);

const fieldLabels = {
  duration: "时间安排",
  travelersCount: "同行人数",
  interests: "兴趣偏好",
  budgetRange: "预算范围",
  travelStyle: "旅游风格"
};

const profileChips = computed(() => {
  const chips = [];
  const profile = props.profile || {};

  if (profile.city) {
    chips.push({ key: "city", label: `目的地 · ${profile.city}` });
  }
  if (profile.duration) {
    chips.push({ key: "duration", label: `${profile.duration} 天` });
  }
  if (profile.travelersCount) {
    chips.push({ key: "travelersCount", label: `${profile.travelersCount} 人同行` });
  }
  if (Array.isArray(profile.interests) && profile.interests.length) {
    chips.push({ key: "interests", label: profile.interests.slice(0, 3).join(" / ") });
  }
  if (profile.budgetRange?.label) {
    chips.push({ key: "budgetRange", label: `预算 ${profile.budgetRange.label}` });
  }
  if (profile.travelStyle) {
    chips.push({ key: "travelStyle", label: profile.travelStyle });
  }
  return chips;
});

const missingFieldLabels = computed(() =>
  props.missingFields.map((field) => fieldLabels[field] || field)
);
</script>

<template>
  <section class="rounded-[26px] border border-amber-100 bg-gradient-to-br from-amber-50/90 via-white to-cyan-50/80 px-5 py-5 shadow-sm shadow-amber-200/20">
    <div class="flex flex-col gap-3 xl:flex-row xl:items-start xl:justify-between">
      <div>
        <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-amber-500">行前规划</p>
        <h3 class="mt-1 text-lg font-semibold text-slate-900">先把出行条件说清楚，再给你多套杭州方案。</h3>
      </div>
      <span
        class="rounded-full px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em]"
        :class="
          planningStage === 'ready' || selectedOptionId
            ? 'bg-emerald-50 text-emerald-700'
            : 'bg-amber-100/80 text-amber-700'
        "
      >
        {{ selectedOptionId ? "已选方案" : planningStage === "ready" ? "方案已生成" : "信息采集中" }}
      </span>
    </div>

    <div v-if="profileChips.length" class="mt-4 flex flex-wrap gap-2">
      <span
        v-for="item in profileChips"
        :key="item.key"
        class="rounded-full border border-white/80 bg-white/90 px-3 py-1 text-xs font-medium text-slate-600"
      >
        {{ item.label }}
      </span>
    </div>

    <div class="mt-4 rounded-2xl border border-white/70 bg-white/85 px-4 py-4 text-sm leading-7 text-slate-600">
      <p v-if="planningSummary">{{ planningSummary }}</p>
      <p v-else>
        告诉我时间安排、同行人数、兴趣偏好、预算范围和旅游风格，我会先帮你整理出至少三套杭州行前方案。
      </p>
    </div>

    <div v-if="missingFieldLabels.length" class="mt-4">
      <p class="text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">当前还缺</p>
      <div class="mt-2 flex flex-wrap gap-2">
        <span
          v-for="label in missingFieldLabels"
          :key="label"
          class="rounded-full bg-amber-100 px-3 py-1 text-xs font-medium text-amber-700"
        >
          {{ label }}
        </span>
      </div>
    </div>

    <div v-if="planOptions.length" class="mt-5 space-y-4">
      <article
        v-for="option in planOptions"
        :key="option.optionId"
        class="rounded-[24px] border border-white/80 bg-white/92 p-5 shadow-sm shadow-slate-900/5"
      >
        <div class="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
          <div>
            <div class="flex flex-wrap items-center gap-2">
              <h4 class="text-lg font-semibold text-slate-900">{{ option.title }}</h4>
              <span
                v-if="selectedOptionId === option.optionId"
                class="rounded-full bg-emerald-50 px-3 py-1 text-xs font-semibold text-emerald-700"
              >
                当前已应用
              </span>
            </div>
            <p class="mt-2 text-sm leading-7 text-slate-600">{{ option.suitableFor }}</p>
          </div>

          <div class="rounded-2xl bg-slate-50 px-4 py-3 text-sm text-slate-600">
            <p class="text-xs uppercase tracking-[0.22em] text-slate-400">预算概览</p>
            <p class="mt-1 font-semibold text-slate-900">{{ option.budgetOverview?.label || "待估算" }}</p>
          </div>
        </div>

        <p class="mt-4 text-sm leading-7 text-slate-700">{{ option.summary }}</p>

        <div class="mt-4 grid gap-4 xl:grid-cols-[1.1fr_0.9fr]">
          <div class="rounded-2xl border border-slate-200/80 bg-slate-50/70 px-4 py-4">
            <p class="text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">每日路线</p>
            <div class="mt-3 space-y-3">
              <article
                v-for="dayRoute in option.dayRoutes"
                :key="dayRoute.dayLabel"
                class="rounded-2xl border border-white/80 bg-white/90 px-4 py-3"
              >
                <p class="text-sm font-semibold text-slate-900">{{ dayRoute.dayLabel }}</p>
                <p class="mt-2 text-sm leading-7 text-slate-600">
                  {{ dayRoute.stops.map((stop) => stop.name).join(" → ") }}
                </p>
              </article>
            </div>
          </div>

          <div class="space-y-4">
            <div class="rounded-2xl border border-slate-200/80 bg-slate-50/70 px-4 py-4">
              <p class="text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">亮点</p>
              <ul class="mt-3 space-y-2 text-sm leading-7 text-slate-600">
                <li v-for="item in option.highlights" :key="item">• {{ item }}</li>
              </ul>
            </div>

            <div class="rounded-2xl border border-slate-200/80 bg-slate-50/70 px-4 py-4">
              <p class="text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">注意事项</p>
              <ul class="mt-3 space-y-2 text-sm leading-7 text-slate-600">
                <li v-for="item in option.notes" :key="item">• {{ item }}</li>
              </ul>
            </div>
          </div>
        </div>

        <div class="mt-4 flex justify-end">
          <button
            type="button"
            class="rounded-2xl bg-gradient-to-r from-blue-600 to-cyan-500 px-4 py-3 text-sm font-semibold text-white shadow-lg shadow-blue-500/15 transition hover:-translate-y-0.5"
            @click="emit('select-option', option.optionId)"
          >
            {{ selectedOptionId === option.optionId ? "已同步到当前工作台" : "应用这套方案" }}
          </button>
        </div>
      </article>
    </div>
  </section>
</template>

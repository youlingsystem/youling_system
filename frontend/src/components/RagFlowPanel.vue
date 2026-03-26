<script setup>
import { computed } from "vue";

const props = defineProps({
  preferences: {
    type: Object,
    default: null
  },
  routes: {
    type: Array,
    default: () => []
  },
  loading: {
    type: Boolean,
    default: false
  }
});

const stopCount = computed(() =>
  props.routes.reduce((count, dayRoute) => count + (Array.isArray(dayRoute) ? dayRoute.length : 0), 0)
);

const steps = computed(() => [
  {
    title: "解析需求",
    detail: props.preferences
      ? `已识别 ${props.preferences.theme} / ${props.preferences.days} 天 / ${props.preferences.energy} 强度`
      : "等待输入旅行主题、天数和强度",
    status: props.preferences ? "completed" : props.loading ? "active" : "waiting"
  },
  {
    title: "生成路线",
    detail: stopCount.value ? `当前已生成 ${stopCount.value} 个站点` : "根据你的偏好整理按天路线",
    status: stopCount.value ? "completed" : props.loading ? "active" : "waiting"
  },
  {
    title: "同步地图",
    detail: stopCount.value ? "路线节点已同步给地图和伴游卡片" : "等待路线结果进入地图",
    status: stopCount.value ? "completed" : props.loading ? "active" : "waiting"
  },
  {
    title: "联动图谱",
    detail: stopCount.value ? "知识图谱节点将按路线高亮" : "等待路线生成后自动联动",
    status: stopCount.value ? "completed" : "waiting"
  }
]);
</script>

<template>
  <section class="glass-panel overflow-hidden">
    <div class="flex items-center justify-between border-b border-slate-200/70 px-6 py-5">
      <div>
        <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">进度</p>
        <h2 class="mt-1 text-lg font-semibold text-slate-900">这次规划已经走到哪一步</h2>
      </div>
      <span
        class="rounded-full px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em]"
        :class="loading ? 'bg-cyan-50 text-cyan-700' : 'border border-slate-200 bg-white/80 text-slate-500'"
      >
        {{ loading ? "进行中" : "待开始" }}
      </span>
    </div>

    <div class="space-y-4 px-6 py-5">
      <article
        v-for="(step, index) in steps"
        :key="step.title"
        class="flex gap-4 rounded-[24px] border px-4 py-4"
        :class="
          step.status === 'completed'
            ? 'border-emerald-100 bg-emerald-50/80'
            : step.status === 'active'
              ? 'border-cyan-100 bg-cyan-50/80'
              : 'border-slate-200 bg-white/80'
        "
      >
        <div
          class="flex h-11 w-11 shrink-0 items-center justify-center rounded-full text-sm font-semibold"
          :class="
            step.status === 'completed'
              ? 'bg-emerald-500 text-white'
              : step.status === 'active'
                ? 'bg-cyan-500 text-white'
                : 'bg-slate-200 text-slate-600'
          "
        >
          {{ index + 1 }}
        </div>
        <div class="min-w-0">
          <div class="flex items-center gap-3">
            <h3 class="text-sm font-semibold text-slate-900">{{ step.title }}</h3>
            <span
              class="rounded-full px-2 py-1 text-[10px] font-semibold uppercase tracking-[0.18em]"
              :class="
                step.status === 'completed'
                  ? 'bg-emerald-100 text-emerald-700'
                  : step.status === 'active'
                    ? 'bg-cyan-100 text-cyan-700'
                    : 'bg-slate-100 text-slate-500'
              "
            >
              {{ step.status === "completed" ? "已完成" : step.status === "active" ? "进行中" : "等待中" }}
            </span>
          </div>
          <p class="mt-2 text-sm leading-7 text-slate-600">{{ step.detail }}</p>
        </div>
      </article>
    </div>
  </section>
</template>

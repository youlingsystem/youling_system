<script setup>
import { computed } from "vue";

const props = defineProps({
  routes: {
    type: Array,
    default: () => []
  },
  title: {
    type: String,
    default: "路线总览"
  },
  subtitle: {
    type: String,
    default: "生成结果会按天拆分到这里。"
  },
  emptyText: {
    type: String,
    default: "发送一条旅行需求后，这里会出现按天整理好的路线摘要。"
  }
});

const normalizedRoutes = computed(() =>
  props.routes.map((dayRoute, index) => ({
    dayIndex: index,
    stops: Array.isArray(dayRoute) ? dayRoute : []
  }))
);

const totalStops = computed(() =>
  normalizedRoutes.value.reduce((count, item) => count + item.stops.length, 0)
);
</script>

<template>
  <section class="glass-panel overflow-hidden">
    <div class="flex items-center justify-between border-b border-slate-200/70 px-6 py-5">
      <div>
        <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">路线摘要</p>
        <h2 class="mt-1 text-lg font-semibold text-slate-900">{{ title }}</h2>
      </div>
      <span class="rounded-full border border-slate-200 bg-white/80 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-slate-500">
        {{ totalStops }} 个站点
      </span>
    </div>

    <div v-if="normalizedRoutes.length" class="grid gap-4 px-6 py-5 xl:grid-cols-2">
      <article
        v-for="day in normalizedRoutes"
        :key="`route-day-${day.dayIndex}`"
        class="rounded-[26px] border border-white/70 bg-white/85 p-5"
      >
        <div class="flex items-center justify-between gap-4">
          <div>
            <p class="text-xs uppercase tracking-[0.24em] text-slate-400">第 {{ day.dayIndex + 1 }} 天</p>
            <p class="mt-2 text-base font-semibold text-slate-900">第 {{ day.dayIndex + 1 }} 天</p>
          </div>
          <span class="rounded-full bg-blue-50 px-3 py-1 text-xs font-semibold text-blue-700">
            {{ day.stops.length }} 个站点
          </span>
        </div>

        <div class="mt-4 space-y-3">
          <article
            v-for="(stop, stopIndex) in day.stops"
            :key="`${stop.id || stop.name}-${stopIndex}`"
            class="rounded-2xl border border-slate-200/80 bg-slate-50/85 px-4 py-3"
          >
            <div class="flex items-start gap-3">
              <span class="mt-0.5 inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-blue-600 to-cyan-400 text-xs font-bold text-white">
                {{ stopIndex + 1 }}
              </span>
              <div class="min-w-0">
                <p class="font-semibold text-slate-900">{{ stop.name }}</p>
                <p class="mt-1 text-sm leading-6 text-slate-600">{{ stop.description || "已进入路线，等待地图与伴游联动。" }}</p>
              </div>
            </div>
          </article>
        </div>
      </article>
    </div>

    <div v-else class="px-6 py-10">
      <div class="rounded-[26px] border border-dashed border-slate-200 bg-white/65 px-5 py-8 text-sm leading-7 text-slate-500">
        <p class="font-medium text-slate-700">{{ subtitle }}</p>
        <p class="mt-2">{{ emptyText }}</p>
      </div>
    </div>
  </section>
</template>

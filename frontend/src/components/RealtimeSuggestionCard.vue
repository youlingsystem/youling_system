<script setup>
const props = defineProps({
  visible: {
    type: Boolean,
    default: false
  },
  collapsed: {
    type: Boolean,
    default: false
  },
  loading: {
    type: Boolean,
    default: false
  },
  currentStop: {
    type: Object,
    default: null
  },
  weatherText: {
    type: String,
    default: ""
  },
  distanceLabel: {
    type: String,
    default: "--"
  },
  visitDurationLabel: {
    type: String,
    default: ""
  },
  contextSummary: {
    type: String,
    default: ""
  },
  suggestion: {
    type: Object,
    default: null
  },
  question: {
    type: String,
    default: ""
  }
});

const emit = defineEmits([
  "toggle-collapse",
  "run-action",
  "update:question",
  "submit-question",
  "quick-question"
]);
</script>

<template>
  <div
    v-if="visible && currentStop"
    class="absolute left-4 right-4 top-6 z-[1000] w-auto rounded-[28px] border border-white/60 bg-white/90 p-5 shadow-2xl shadow-slate-900/10 backdrop-blur-xl sm:left-1/2 sm:right-auto sm:w-[min(460px,calc(100%-3rem))] sm:-translate-x-1/2 xl:w-[min(460px,calc(100%-7rem))]"
  >
    <div class="flex items-start justify-between gap-4">
      <div>
        <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">行中建议</p>
        <h3 class="mt-1 text-2xl font-semibold text-slate-900">即将到达：{{ currentStop.name }}</h3>
        <p class="mt-2 text-sm leading-6 text-slate-500">{{ contextSummary }}</p>
      </div>
      <div class="flex items-center gap-3">
        <span class="rounded-full bg-cyan-50 px-3 py-1 text-sm font-medium text-cyan-700">{{ weatherText }}</span>
        <button type="button" class="rounded-full bg-slate-100 p-2 text-slate-500" @click="emit('toggle-collapse')">
          <i :class="collapsed ? 'bi bi-chevron-down' : 'bi bi-chevron-up'"></i>
        </button>
      </div>
    </div>

    <div v-show="!collapsed" class="mt-4 space-y-4">
      <div class="flex flex-wrap gap-2">
        <span class="rounded-full bg-slate-100 px-3 py-1 text-sm text-slate-600">{{ distanceLabel }}</span>
        <span class="rounded-full bg-slate-100 px-3 py-1 text-sm text-slate-600">{{ visitDurationLabel }}</span>
        <span
          v-if="suggestion?.routeNote"
          class="rounded-full bg-amber-50 px-3 py-1 text-sm text-amber-700"
        >
          {{ suggestion.routeNote }}
        </span>
      </div>

      <div v-if="loading" class="space-y-3">
        <div class="h-5 animate-pulse rounded-full bg-slate-200/80"></div>
        <div class="h-5 animate-pulse rounded-full bg-slate-200/70"></div>
        <div class="h-16 animate-pulse rounded-[22px] bg-slate-200/60"></div>
      </div>

      <template v-else>
        <article class="rounded-[24px] border border-slate-200/80 bg-slate-50/85 px-4 py-4">
          <p class="text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">当前建议</p>
          <p class="mt-2 text-sm font-semibold leading-7 text-slate-900">
            {{ suggestion?.currentAdvice || "快到下一站时，这里会自动给你一个更贴合当前上下文的建议。" }}
          </p>
        </article>

        <article class="rounded-[24px] border border-slate-200/80 bg-white/90 px-4 py-4">
          <p class="text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">为什么这样建议</p>
          <p class="mt-2 text-sm leading-7 text-slate-600">
            {{ suggestion?.reason || "系统会结合天气、距离、剩余路线和节奏来调整建议。" }}
          </p>
        </article>

        <div v-if="suggestion?.actionItems?.length" class="space-y-2">
          <p class="text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">建议动作</p>
          <div
            v-for="(item, index) in suggestion.actionItems"
            :key="`${item}-${index}`"
            class="rounded-2xl bg-cyan-50/80 px-4 py-3 text-sm leading-6 text-cyan-800"
          >
            {{ item }}
          </div>
        </div>

        <div class="flex flex-wrap gap-3">
          <button class="rounded-full bg-cyan-50 px-4 py-2 text-sm font-medium text-cyan-700" @click="emit('run-action', 'shelter')">先看室内方案</button>
          <button class="rounded-full bg-cyan-50 px-4 py-2 text-sm font-medium text-cyan-700" @click="emit('run-action', 'meal')">现在先吃饭</button>
          <button class="rounded-full bg-cyan-50 px-4 py-2 text-sm font-medium text-cyan-700" @click="emit('run-action', 'photo')">优先拍照点</button>
          <button class="rounded-full bg-cyan-50 px-4 py-2 text-sm font-medium text-cyan-700" @click="emit('run-action', 'continue')">继续前往</button>
        </div>

        <div v-if="suggestion?.quickQuestions?.length" class="flex flex-wrap gap-2">
          <button
            v-for="item in suggestion.quickQuestions"
            :key="item"
            type="button"
            class="rounded-full border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-600 transition hover:border-blue-200 hover:text-blue-700"
            @click="emit('quick-question', item)"
          >
            {{ item }}
          </button>
        </div>

        <div class="flex gap-3">
          <input
            :value="question"
            type="text"
            class="flex-1 rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none focus:border-blue-300"
            placeholder="继续问，例如：现在要不要先吃饭？"
            @input="emit('update:question', $event.target.value)"
            @keydown.enter.prevent="emit('submit-question')"
          />
          <button
            type="button"
            class="rounded-2xl bg-gradient-to-r from-blue-600 to-cyan-500 px-4 py-3 text-sm font-semibold text-white"
            @click="emit('submit-question')"
          >
            问问 AI
          </button>
        </div>
      </template>
    </div>
  </div>
</template>

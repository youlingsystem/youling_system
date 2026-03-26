<script setup>
import { computed, reactive } from "vue";
import DOMPurify from "dompurify";
import { marked } from "marked";
import PreTripPlanBoard from "@/components/PreTripPlanBoard.vue";

const props = defineProps({
  messages: {
    type: Array,
    required: true
  },
  modelValue: {
    type: String,
    required: true
  },
  loading: {
    type: Boolean,
    default: false
  },
  error: {
    type: String,
    default: ""
  },
  preferences: {
    type: Object,
    default: null
  },
  quickPrompts: {
    type: Array,
    default: () => []
  },
  travelProfile: {
    type: Object,
    default: () => ({})
  },
  profileMissingFields: {
    type: Array,
    default: () => []
  },
  preTripPlanOptions: {
    type: Array,
    default: () => []
  },
  preTripPlanningSummary: {
    type: String,
    default: ""
  },
  preTripPlanningStage: {
    type: String,
    default: "collecting"
  },
  selectedPlanOptionId: {
    type: String,
    default: ""
  }
});

const emit = defineEmits(["update:modelValue", "send", "quick-prompt", "select-plan-option"]);
const collapsedMap = reactive({});

marked.setOptions({
  gfm: true,
  breaks: true
});

const renderedMessages = computed(() =>
  props.messages.map((message) => ({
    ...message,
    renderedContent: sanitizeMarkdown(message.content),
    renderedReasoning: sanitizeMarkdown(message.reasoning)
  }))
);

function sanitizeMarkdown(source) {
  const html = marked.parse(source || "");
  return DOMPurify.sanitize(html, {
    USE_PROFILES: { html: true }
  });
}

function submit() {
  emit("send");
}

function onEnter(event) {
  if (event.shiftKey) return;
  event.preventDefault();
  submit();
}

function toggleReasoning(id) {
  collapsedMap[id] = !collapsedMap[id];
}
</script>

<template>
  <section class="glass-panel flex min-h-[720px] flex-col overflow-hidden">
    <div class="flex items-center justify-between border-b border-slate-200/70 px-6 py-5">
      <div>
        <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">智能对话</p>
        <h2 class="mt-1 text-lg font-semibold text-slate-900">说说你想怎么玩</h2>
      </div>
      <span
        class="rounded-full border border-cyan-200 bg-cyan-50 px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em] text-cyan-700"
      >
        实时回答
      </span>
    </div>

    <div v-if="quickPrompts.length" class="px-6 pt-5">
      <div class="panel-scrollbar flex gap-3 overflow-x-auto pb-1">
        <button
          v-for="prompt in quickPrompts"
          :key="prompt"
          type="button"
          class="shrink-0 rounded-full border border-white/70 bg-white/80 px-4 py-2 text-sm font-medium text-slate-600 transition hover:-translate-y-0.5 hover:border-blue-200 hover:text-blue-700"
          @click="$emit('quick-prompt', prompt)"
        >
          {{ prompt }}
        </button>
      </div>
    </div>

    <div class="panel-scrollbar flex-1 space-y-4 overflow-y-auto px-6 py-5">
      <PreTripPlanBoard
        :profile="travelProfile"
        :missing-fields="profileMissingFields"
        :planning-stage="preTripPlanningStage"
        :planning-summary="preTripPlanningSummary"
        :plan-options="preTripPlanOptions"
        :selected-option-id="selectedPlanOptionId"
        @select-option="$emit('select-plan-option', $event)"
      />

      <div
        v-if="preferences"
        class="rounded-2xl border border-sky-100 bg-sky-50/80 px-4 py-3 text-sm text-slate-700"
      >
        <strong class="mr-2 text-slate-900">已识别旅行偏好</strong>
        <span class="mr-2 rounded-full bg-blue-600 px-3 py-1 text-xs text-white">{{ preferences.theme }}</span>
        <span class="mr-2 rounded-full bg-slate-700 px-3 py-1 text-xs text-white">{{ preferences.days }} 天</span>
        <span class="rounded-full bg-cyan-500 px-3 py-1 text-xs text-white">{{ preferences.energy }} 强度</span>
      </div>

      <div
        v-for="message in renderedMessages"
        :key="message.id"
        :class="message.role === 'user' ? 'flex justify-end' : 'flex justify-start'"
      >
        <article
          :class="
            message.role === 'user'
              ? 'max-w-[85%] rounded-[26px] rounded-br-md bg-gradient-to-br from-blue-600 to-cyan-500 px-5 py-4 text-white shadow-lg shadow-blue-500/15'
              : 'max-w-[92%] rounded-[28px] rounded-tl-md border border-white/70 bg-white/90 px-5 py-4 text-slate-800 shadow-lg shadow-slate-900/5'
          "
        >
          <div v-if="message.reasoning" class="mb-4 overflow-hidden rounded-2xl border border-blue-100 bg-blue-50/70">
            <button
              type="button"
              class="flex w-full items-center justify-between px-4 py-3 text-left text-sm font-semibold text-blue-800"
              @click="toggleReasoning(message.id)"
            >
              <span class="flex items-center gap-2">
                <i class="bi bi-lightbulb"></i>
                补充说明
              </span>
              <i :class="collapsedMap[message.id] ? 'bi bi-chevron-up' : 'bi bi-chevron-down'"></i>
            </button>
            <div
              v-show="collapsedMap[message.id]"
              class="border-t border-blue-100 px-4 py-3 text-sm leading-7 text-slate-600"
              v-html="message.renderedReasoning"
            ></div>
          </div>

          <div class="prose prose-slate max-w-none prose-headings:mb-3 prose-headings:mt-4 prose-p:my-2 prose-li:my-1">
            <div v-html="message.renderedContent"></div>
          </div>

          <div v-if="message.pending" class="mt-3 inline-flex items-center gap-2 text-xs text-slate-400">
            <span class="h-2 w-2 animate-pulse rounded-full bg-cyan-400"></span>
            正在整理
          </div>
        </article>
      </div>
    </div>

    <div v-if="error" class="mx-6 mb-4 rounded-2xl border border-rose-200 bg-rose-50/85 px-4 py-3 text-sm text-rose-700">
      <i class="bi bi-exclamation-triangle mr-2"></i>
      {{ error }}
    </div>

    <div class="border-t border-slate-200/70 px-6 py-5">
      <div class="flex flex-col gap-3 rounded-[26px] border border-white/70 bg-white/85 p-3 shadow-inner shadow-white/60 md:flex-row md:items-end">
        <label class="flex-1">
          <span class="sr-only">旅行需求</span>
          <textarea
            :value="modelValue"
            rows="3"
            class="panel-scrollbar min-h-[92px] w-full resize-none rounded-2xl border border-slate-200 bg-slate-50/70 px-4 py-3 text-[15px] leading-7 text-slate-800 outline-none transition focus:border-blue-300 focus:bg-white"
            placeholder="请输入你的旅行需求，例如：想去杭州体验茶文化，安排 2 天轻松一点的路线"
            @input="$emit('update:modelValue', $event.target.value)"
            @keydown.enter="onEnter"
          ></textarea>
        </label>

        <button
          type="button"
          class="inline-flex h-12 items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-blue-600 to-cyan-500 px-5 text-sm font-semibold text-white shadow-lg shadow-blue-500/20 transition hover:-translate-y-0.5 disabled:cursor-not-allowed disabled:opacity-70"
          :disabled="loading"
          @click="submit"
        >
          <i :class="loading ? 'bi bi-arrow-repeat animate-spin' : 'bi bi-send'"></i>
          {{ loading ? "发送中" : "发送" }}
        </button>
      </div>
    </div>
  </section>
</template>

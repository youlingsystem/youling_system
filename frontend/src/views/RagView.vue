<script setup>
import { computed, reactive } from "vue";
import AppShell from "@/layouts/AppShell.vue";
import PlannerPanel from "@/components/PlannerPanel.vue";
import TravelMapPanel from "@/components/TravelMapPanel.vue";
import RouteSummaryPanel from "@/components/RouteSummaryPanel.vue";
import RagFlowPanel from "@/components/RagFlowPanel.vue";
import { useUnifiedDashboard } from "@/composables/useUnifiedDashboard";
import { QUICK_PROMPTS } from "@/lib/presets";

const {
  input,
  messages,
  preferences,
  routes,
  plannerLoading,
  dataLoading,
  lastError,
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
} = useUnifiedDashboard();

const shellBusy = computed(() => plannerLoading.value || dataLoading.value);
const ragForm = reactive({
  theme: "文化体验",
  days: 2,
  energy: "中等"
});

function handleSend() {
  sendMessage(input.value);
}

function handleAgentQuestion(prompt) {
  if (!prompt || !String(prompt).trim()) {
    return;
  }
  sendMessage(String(prompt).trim());
}

function runStructuredPlan() {
  sendMessage(`请帮我规划一个 ${ragForm.days} 天的杭州${ragForm.theme}路线，整体强度保持${ragForm.energy}。`);
}
</script>

<template>
  <AppShell
    eyebrow="路线地图"
    title="先定大方向，再把路线慢慢收紧。"
    description="如果你已经大致知道想怎么玩，这一页更适合快速生成路线、对照地图查看动线，再根据结果继续微调。"
  >
    <div class="grid gap-6 xl:grid-cols-[380px_minmax(0,1fr)]">
      <section class="glass-panel px-6 py-6">
        <div class="flex items-center justify-between">
          <div>
            <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">快速设置</p>
            <h2 class="mt-1 text-lg font-semibold text-slate-900">快速生成路线</h2>
          </div>
        </div>

        <div class="mt-5 grid gap-4 md:grid-cols-3 xl:grid-cols-1">
          <label class="block">
            <span class="mb-2 block text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">主题</span>
            <select v-model="ragForm.theme" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none transition focus:border-blue-300">
              <option value="文化体验">文化体验</option>
              <option value="历史文化">历史文化</option>
              <option value="茶文化">茶文化</option>
              <option value="自然风光">自然风光</option>
              <option value="亲子游">亲子游</option>
            </select>
          </label>

          <label class="block">
            <span class="mb-2 block text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">天数</span>
            <select v-model="ragForm.days" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none transition focus:border-blue-300">
              <option :value="1">1 天</option>
              <option :value="2">2 天</option>
              <option :value="3">3 天</option>
            </select>
          </label>

          <label class="block">
            <span class="mb-2 block text-xs font-semibold uppercase tracking-[0.22em] text-slate-400">强度</span>
            <select v-model="ragForm.energy" class="w-full rounded-2xl border border-slate-200 bg-white px-4 py-3 text-sm outline-none transition focus:border-blue-300">
              <option value="低">低</option>
              <option value="中等">中等</option>
              <option value="高">高</option>
            </select>
          </label>
        </div>

        <button
          type="button"
          class="mt-5 inline-flex items-center justify-center gap-2 rounded-2xl bg-gradient-to-r from-blue-600 to-cyan-500 px-5 py-3 text-sm font-semibold text-white shadow-lg shadow-blue-500/20 transition hover:-translate-y-0.5 disabled:opacity-70"
          :disabled="shellBusy"
          @click="runStructuredPlan"
        >
          <i :class="shellBusy ? 'bi bi-arrow-repeat animate-spin' : 'bi bi-stars'"></i>
          {{ shellBusy ? "生成中" : "按结构化参数生成" }}
        </button>

        <div class="mt-5 rounded-[24px] border border-cyan-100 bg-cyan-50/80 px-4 py-4 text-sm leading-7 text-cyan-800">
          适合先把主题、天数和节奏定下来，再看地图和路线是否顺手。
        </div>
      </section>

      <RagFlowPanel :preferences="preferences" :routes="routes" :loading="shellBusy" />
    </div>

    <div class="grid gap-6 xl:grid-cols-[minmax(0,0.86fr)_minmax(0,1.14fr)]">
      <PlannerPanel
        v-model="input"
        :messages="messages"
        :loading="plannerLoading"
        :error="lastError"
        :preferences="preferences"
        :quick-prompts="QUICK_PROMPTS"
        :travel-profile="travelProfile"
        :profile-missing-fields="profileMissingFields"
        :pre-trip-plan-options="preTripPlanOptions"
        :pre-trip-planning-summary="preTripPlanningSummary"
        :pre-trip-planning-stage="preTripPlanningStage"
        :selected-plan-option-id="selectedPlanOptionId"
        @send="handleSend"
        @quick-prompt="applyQuickPrompt"
        @select-plan-option="selectPreTripPlanOption"
      />

      <TravelMapPanel
        :routes="routes"
        :loading="shellBusy"
        @agent-question="handleAgentQuestion"
        @context-change="updateCompanionContext"
      />
    </div>

    <RouteSummaryPanel
      :routes="routes"
      title="路线结果"
      subtitle="这里可以按天检查路线是否合理，看看要不要再改。"
    />
  </AppShell>
</template>

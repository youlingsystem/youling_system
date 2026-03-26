<script setup>
import { computed } from "vue";
import AppShell from "@/layouts/AppShell.vue";
import PlannerPanel from "@/components/PlannerPanel.vue";
import RouteSummaryPanel from "@/components/RouteSummaryPanel.vue";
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
  selectPreTripPlanOption
} = useUnifiedDashboard();

const shellBusy = computed(() => plannerLoading.value || dataLoading.value);

function handleSend() {
  sendMessage(input.value);
}
</script>

<template>
  <AppShell
    eyebrow="对话助手"
    title="专注聊需求，把想法慢慢说清楚。"
    description="如果你更习惯先把需求聊明白，再看路线怎么变化，这一页会更适合。旁边会同步显示当前行程和景点讲解摘要。"
  >
    <div class="grid gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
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

      <div class="space-y-6">
        <section class="glass-panel px-6 py-6">
          <div class="flex items-center justify-between">
            <div>
              <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">当前状态</p>
              <h2 class="mt-1 text-lg font-semibold text-slate-900">这次对话里已经整理出的信息</h2>
            </div>
            <span
              class="rounded-full px-3 py-1 text-[11px] font-semibold uppercase tracking-[0.18em]"
              :class="shellBusy ? 'bg-cyan-50 text-cyan-700' : 'border border-slate-200 bg-white/80 text-slate-500'"
            >
              {{ shellBusy ? "更新中" : "已准备好" }}
            </span>
          </div>

          <div class="mt-5 space-y-4">
            <article class="rounded-[24px] border border-white/70 bg-white/80 px-4 py-4">
              <p class="text-sm font-semibold text-slate-900">对话进度</p>
              <p class="mt-2 text-sm leading-7 text-slate-600">
                当前已经整理出 {{ messages.length }} 条对话内容，继续追问时会沿用这次会话的上下文。
              </p>
            </article>

            <article class="rounded-[24px] border border-white/70 bg-white/80 px-4 py-4">
              <p class="text-sm font-semibold text-slate-900">当前路线</p>
              <p class="mt-2 text-sm leading-7 text-slate-600">
                已同步 {{ flattenedStops.length }} 个路线站点。{{ companionStop ? `当前讲解焦点在 ${companionStop}` : "还没有进入景点讲解阶段。" }}
              </p>
            </article>

            <article class="rounded-[24px] border border-white/70 bg-white/80 px-4 py-4">
              <p class="text-sm font-semibold text-slate-900">景点讲解摘要</p>
              <p class="mt-2 whitespace-pre-line text-sm leading-7 text-slate-600">
                {{ companionContext || "进入某个景点后，这里会同步显示讲解要点。" }}
              </p>
            </article>
          </div>
        </section>

        <RouteSummaryPanel
          :routes="routes"
          title="当前路线摘要"
          subtitle="对话推进后，这里会同步更新。"
        />
      </div>
    </div>
  </AppShell>
</template>

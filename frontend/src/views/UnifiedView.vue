<script setup>
import { computed } from "vue";
import AppShell from "@/layouts/AppShell.vue";
import PlannerPanel from "@/components/PlannerPanel.vue";
import TravelMapPanel from "@/components/TravelMapPanel.vue";
import KnowledgeGraphPanel from "@/components/KnowledgeGraphPanel.vue";
import { useUnifiedDashboard } from "@/composables/useUnifiedDashboard";
import { QUICK_PROMPTS } from "@/lib/presets";

const {
  input,
  messages,
  preferences,
  routes,
  graphData,
  plannerLoading,
  dataLoading,
  lastError,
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
} = useUnifiedDashboard();

const shellBusy = computed(() => plannerLoading.value || dataLoading.value);

function handleSend() {
  sendMessage(input.value);
}

function handleAgentQuestion(prompt) {
  if (!prompt || !String(prompt).trim()) {
    return;
  }
  sendMessage(String(prompt).trim());
}
</script>

<template>
  <AppShell
    eyebrow="行程总览"
    title="把路线、地图和景点关系放在同一页里。"
    description="适合一边提需求、一边看地图推进和景点关系变化。你可以直接在这里完成从规划到调整的整个过程。"
  >
    <template #heroAside>
      <div class="grid gap-3 sm:grid-cols-2">
        <article class="rounded-[24px] border border-white/80 bg-white/80 px-5 py-4">
          <p class="text-xs uppercase tracking-[0.22em] text-slate-400">当前体验</p>
          <p class="mt-2 text-sm font-semibold text-slate-900">边聊边看路线变化</p>
        </article>
        <article class="rounded-[24px] border border-white/80 bg-white/80 px-5 py-4">
          <p class="text-xs uppercase tracking-[0.22em] text-slate-400">适合</p>
          <p class="mt-2 text-sm font-semibold text-slate-900">第一次整体规划时使用</p>
        </article>
      </div>
    </template>

    <div class="grid items-start gap-6 xl:grid-cols-[minmax(0,0.84fr)_minmax(0,1.16fr)]">
      <div class="min-w-0">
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
      </div>

      <div class="min-w-0">
        <TravelMapPanel
          :routes="routes"
          :loading="shellBusy"
          @agent-question="handleAgentQuestion"
          @context-change="updateCompanionContext"
        />
      </div>
    </div>

    <KnowledgeGraphPanel :graph-data="graphData" :routes="routes" :focus-node-name="companionStop" />
  </AppShell>
</template>

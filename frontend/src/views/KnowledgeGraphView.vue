<script setup>
import { computed, onMounted, ref } from "vue";
import AppShell from "@/layouts/AppShell.vue";
import PlannerPanel from "@/components/PlannerPanel.vue";
import KnowledgeGraphPanel from "@/components/KnowledgeGraphPanel.vue";
import RouteSummaryPanel from "@/components/RouteSummaryPanel.vue";
import { useUnifiedDashboard } from "@/composables/useUnifiedDashboard";
import { fetchKnowledgeGraphData } from "@/lib/api";
import { QUICK_PROMPTS } from "@/lib/presets";

const {
  input,
  messages,
  preferences,
  routes,
  graphData,
  plannerLoading,
  lastError,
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

const fallbackGraphData = ref({ nodes: [], links: [], categories: [] });
const displayGraphData = computed(() =>
  graphData.value?.nodes?.length ? graphData.value : fallbackGraphData.value
);

function handleSend() {
  sendMessage(input.value);
}

onMounted(async () => {
  if (graphData.value?.nodes?.length) {
    return;
  }

  try {
    fallbackGraphData.value = await fetchKnowledgeGraphData();
  } catch {
    fallbackGraphData.value = { nodes: [], links: [], categories: [] };
  }
});
</script>

<template>
  <AppShell
    eyebrow="知识图谱"
    title="从景点关系里看懂这座城市。"
    description="如果你想先理解景点之间的联系，再决定路线怎么走，这一页会更适合。生成路线后，图谱也会同步高亮。"
  >
    <div class="grid gap-6 xl:grid-cols-[minmax(0,0.82fr)_minmax(0,1.18fr)]">
      <div class="space-y-6">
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

        <RouteSummaryPanel
          :routes="routes"
          title="当前路线"
          subtitle="这里会同步路线结果，方便你和右侧关系图对照着看。"
        />
      </div>

      <KnowledgeGraphPanel :graph-data="displayGraphData" :routes="routes" />
    </div>
  </AppShell>
</template>

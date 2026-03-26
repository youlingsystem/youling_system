<script setup>
import { computed, onMounted, ref } from "vue";
import AppShell from "@/layouts/AppShell.vue";
import KnowledgeGraphPanel from "@/components/KnowledgeGraphPanel.vue";
import { fetchExplorerGraphData } from "@/lib/api";

const loading = ref(false);
const error = ref("");
const graphData = ref({ nodes: [], links: [], categories: [] });

const stats = computed(() => ({
  nodes: graphData.value?.nodes?.length || 0,
  links: graphData.value?.links?.length || 0,
  categories: graphData.value?.categories?.length || 0
}));

async function loadGraph() {
  loading.value = true;
  error.value = "";

  try {
    graphData.value = await fetchExplorerGraphData();
  } catch (err) {
    error.value = err instanceof Error ? err.message : "景点关系加载失败。";
  } finally {
    loading.value = false;
  }
}

onMounted(loadGraph);
</script>

<template>
  <AppShell
    eyebrow="景点关系"
    title="先看看景点之间是怎么连起来的。"
    description="这里更适合单独浏览景点关系，不一定要先生成路线。你可以直接查看不同类别之间的连接和分布。"
  >
    <template #heroAside>
      <div class="grid gap-3 sm:grid-cols-3">
        <article class="rounded-[24px] border border-white/80 bg-white/80 px-5 py-4">
          <p class="text-xs uppercase tracking-[0.22em] text-slate-400">景点</p>
          <p class="mt-2 text-lg font-semibold text-slate-900">{{ stats.nodes }}</p>
        </article>
        <article class="rounded-[24px] border border-white/80 bg-white/80 px-5 py-4">
          <p class="text-xs uppercase tracking-[0.22em] text-slate-400">连接</p>
          <p class="mt-2 text-lg font-semibold text-slate-900">{{ stats.links }}</p>
        </article>
        <article class="rounded-[24px] border border-white/80 bg-white/80 px-5 py-4">
          <p class="text-xs uppercase tracking-[0.22em] text-slate-400">分类</p>
          <p class="mt-2 text-lg font-semibold text-slate-900">{{ stats.categories }}</p>
        </article>
      </div>
    </template>

    <section class="glass-panel px-6 py-5">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">浏览方式</p>
          <p class="mt-2 text-sm text-slate-600">不需要先规划路线，也可以直接从关系图里浏览景点和分类。</p>
        </div>
        <button
          type="button"
          class="rounded-full bg-slate-900 px-4 py-2 text-sm font-medium text-white transition hover:-translate-y-0.5 disabled:opacity-70"
          :disabled="loading"
          @click="loadGraph"
        >
          {{ loading ? "更新中" : "刷新内容" }}
        </button>
      </div>

      <div v-if="error" class="mt-4 rounded-2xl border border-rose-200 bg-rose-50/85 px-4 py-3 text-sm text-rose-700">
        {{ error }}
      </div>
    </section>

    <KnowledgeGraphPanel :graph-data="graphData" :routes="[]" />
  </AppShell>
</template>

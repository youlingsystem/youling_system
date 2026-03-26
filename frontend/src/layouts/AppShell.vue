<script setup>
import { computed } from "vue";
import { RouterLink, useRoute } from "vue-router";

defineProps({
  eyebrow: {
    type: String,
    default: "智游灵"
  },
  title: {
    type: String,
    required: true
  },
  description: {
    type: String,
    default: ""
  }
});

const route = useRoute();

const navItems = [
  { to: "/", label: "首页" },
  { to: "/unified", label: "行程总览" },
  { to: "/chat", label: "对话助手" },
  { to: "/rag", label: "路线地图" },
  { to: "/travel_note", label: "游记整理" },
  { to: "/knowledge_graph", label: "知识图谱" },
  { to: "/graph", label: "景点关系" }
];

const activePath = computed(() => route.path);
</script>

<template>
  <div class="min-h-screen px-4 py-4 font-body text-slate-800 lg:px-6">
    <div class="mx-auto max-w-[1680px] space-y-4">
      <nav class="glass-panel flex flex-col gap-3 px-5 py-4 xl:flex-row xl:items-center xl:justify-between">
        <div class="flex items-center gap-3">
          <RouterLink
            to="/"
            class="inline-flex h-11 w-11 items-center justify-center rounded-2xl bg-gradient-to-br from-blue-600 to-cyan-400 text-white shadow-lg shadow-blue-500/20"
          >
            <i class="bi bi-geo-alt-fill text-lg"></i>
          </RouterLink>
          <div>
            <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">城市旅行助手</p>
            <p class="text-lg font-semibold text-slate-950">智游灵</p>
          </div>
        </div>

        <div class="flex flex-wrap items-center gap-2">
          <RouterLink
            v-for="item in navItems"
            :key="item.to"
            :to="item.to"
            class="rounded-full px-4 py-2 text-sm font-medium transition"
            :class="
              activePath === item.to
                ? 'bg-slate-900 text-white shadow-lg shadow-slate-900/10'
                : 'border border-white/70 bg-white/75 text-slate-600 hover:-translate-y-0.5 hover:text-blue-700'
            "
          >
            {{ item.label }}
          </RouterLink>
        </div>

        <div class="flex items-center gap-3">
          <slot name="nav-actions"></slot>
        </div>
      </nav>

      <section class="glass-panel px-6 py-5">
        <div class="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
          <div class="max-w-4xl">
            <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">{{ eyebrow }}</p>
            <h1 class="mt-2 font-display text-3xl font-semibold tracking-[-0.04em] text-slate-950 lg:text-[2.8rem]">
              {{ title }}
            </h1>
            <p v-if="description" class="mt-3 max-w-3xl text-[15px] leading-7 text-slate-600">
              {{ description }}
            </p>
          </div>

          <div v-if="$slots.heroAside" class="shrink-0 xl:max-w-[420px]">
            <slot name="heroAside"></slot>
          </div>
        </div>
      </section>

      <slot></slot>
    </div>
  </div>
</template>

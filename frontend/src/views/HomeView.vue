<script setup>
import { ref } from "vue";
import { RouterLink } from "vue-router";
import AppShell from "@/layouts/AppShell.vue";
import { PAGE_LINKS } from "@/lib/presets";

const activePreview = ref("/unified");
</script>

<template>
  <AppShell
    eyebrow="城市旅行助手"
    title="从一句灵感开始，慢慢把旅程安排好。"
    description="你可以先提需求，再看路线、地图、景点关系和到站讲解如何一起变化。页面已经按不同使用场景整理好了，直接选一个入口开始就行。"
  >
    <template #heroAside>
      <div class="grid gap-3 sm:grid-cols-2">
        <article class="rounded-[24px] border border-white/80 bg-white/80 px-5 py-4">
          <p class="text-xs uppercase tracking-[0.22em] text-slate-400">推荐方式</p>
          <p class="mt-2 text-sm font-semibold text-slate-900">先提需求，再边看地图边调整</p>
        </article>
        <article class="rounded-[24px] border border-white/80 bg-white/80 px-5 py-4">
          <p class="text-xs uppercase tracking-[0.22em] text-slate-400">适合场景</p>
          <p class="mt-2 text-sm font-semibold text-slate-900">城市漫游、文化路线、到站伴游</p>
        </article>
      </div>
    </template>

    <section class="grid gap-6 xl:grid-cols-[minmax(0,1.15fr)_420px]">
      <div class="glass-panel px-6 py-6">
        <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">开始方式</p>
        <div class="mt-5 grid gap-4 md:grid-cols-2">
          <article
            v-for="item in PAGE_LINKS"
            :key="item.path"
            class="rounded-[26px] border border-white/75 bg-white/85 p-5"
          >
            <div class="flex items-start justify-between gap-4">
              <div>
                <h2 class="text-lg font-semibold text-slate-900">{{ item.title }}</h2>
                <p class="mt-3 text-sm leading-7 text-slate-600">{{ item.desc }}</p>
              </div>
              <span class="rounded-full bg-cyan-50 px-3 py-1 text-xs font-semibold text-cyan-700">可用</span>
            </div>

            <div class="mt-5 flex flex-wrap gap-3">
              <RouterLink
                :to="item.path"
                class="rounded-full bg-slate-900 px-4 py-2 text-sm font-medium text-white transition hover:-translate-y-0.5"
              >
                进入页面
              </RouterLink>
            </div>
          </article>
        </div>
      </div>

      <aside class="glass-panel px-6 py-6">
        <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">可以做什么</p>
        <div class="mt-4 space-y-4">
          <article class="rounded-[24px] border border-white/70 bg-white/80 px-4 py-4">
            <p class="text-sm font-semibold text-slate-900">一句话生成路线</p>
            <p class="mt-2 text-sm leading-7 text-slate-600">
              不用先研究参数，直接说出你想怎么玩，系统会先帮你整理偏好。
            </p>
          </article>
          <article class="rounded-[24px] border border-white/70 bg-white/80 px-4 py-4">
            <p class="text-sm font-semibold text-slate-900">地图边看边改</p>
            <p class="mt-2 text-sm leading-7 text-slate-600">
              生成路线后，可以结合定位、天气和下一站提示继续微调。
            </p>
          </article>
          <article class="rounded-[24px] border border-white/70 bg-white/80 px-4 py-4">
            <p class="text-sm font-semibold text-slate-900">理解景点关系</p>
            <p class="mt-2 text-sm leading-7 text-slate-600">
              通过知识图谱看景点之间的联系，帮助你理解一条路线为什么这样安排。
            </p>
          </article>
        </div>
      </aside>
    </section>

    <section class="glass-panel px-6 py-6">
      <div class="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <p class="text-[11px] font-semibold uppercase tracking-[0.28em] text-slate-400">页面预览</p>
          <h2 class="mt-1 text-2xl font-semibold text-slate-900">先看看每个页面大概是什么样子。</h2>
          <p class="mt-3 text-sm leading-7 text-slate-600">
            先看看哪个页面最适合你当前的任务，再直接进入使用。
          </p>
        </div>

        <div class="flex flex-wrap gap-2">
          <button
            v-for="item in PAGE_LINKS"
            :key="item.path"
            type="button"
            class="rounded-full px-4 py-2 text-sm font-medium transition"
            :class="
              activePreview === item.path
                ? 'bg-slate-900 text-white'
                : 'border border-white/70 bg-white/75 text-slate-600 hover:text-blue-700'
            "
            @click="activePreview = item.path"
          >
            {{ item.title }}
          </button>
        </div>
      </div>

      <div class="mt-5 overflow-hidden rounded-[28px] border border-slate-200 bg-white/70">
        <iframe :src="activePreview" class="h-[680px] w-full border-0 bg-white"></iframe>
      </div>
    </section>
  </AppShell>
</template>

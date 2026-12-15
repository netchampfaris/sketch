<script setup lang="ts">
/**
 * /features: what Sketch does, one section per feature, in the README's order and words (`features.ts`).
 *
 * Public: a Guest reads it with no session (`router.ts`, `meta.public`). The data is static, so the only thing that
 * waits is a picture: each sits in a box of its own ratio, filled gray, so nothing moves when it lands. Pictures load
 * lazily, and only the current theme's file loads: the other one is `display: none`, which a lazy image never fetches.
 * A feature with two pictures shows them side by side from 640px and stacked on a phone.
 */
import { features, imageUrl } from '../features'
</script>

<template>
  <!-- The same reading column as the Changelog. -->
  <div class="mx-auto max-w-[880px] px-3 pb-24 pt-8 sm:px-5">
    <h1 class="text-[28px] font-semibold leading-tight tracking-[-0.01em] text-ink-gray-9">Features</h1>
    <p class="mt-1 text-p-base text-ink-gray-6">What you and your agent can do in Sketch.</p>

    <section v-for="(feature, at) in features" :id="feature.id" :key="feature.id" class="mt-14 sm:mt-20">
      <h2 class="text-[20px] font-semibold leading-snug text-ink-gray-9">{{ feature.title }}</h2>
      <p class="mt-1.5 max-w-[34rem] text-p-base text-ink-gray-6">{{ feature.line }}</p>
      <div class="mt-6 grid gap-3" :class="feature.shots.length > 1 && 'sm:grid-cols-2'">
        <div
          v-for="shot in feature.shots"
          :key="shot.name"
          class="overflow-hidden rounded-[14px] bg-surface-gray-2"
          :style="{ aspectRatio: `${shot.width} / ${shot.height}` }"
        >
          <img
            v-for="theme in ['light', 'dark'] as const"
            :key="theme"
            class="size-full object-cover"
            :class="theme === 'light' ? 'dark:hidden' : 'hidden dark:block'"
            :src="imageUrl(shot.name, theme)"
            :alt="shot.alt"
            :width="shot.width"
            :height="shot.height"
            :loading="at === 0 ? 'eager' : 'lazy'"
            decoding="async"
          />
        </div>
      </div>
    </section>
  </div>
</template>

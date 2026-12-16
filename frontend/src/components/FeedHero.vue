<script setup lang="ts">
/**
 * The front door on /feed, for a signed-out visitor only: what Sketch is, the one way in, and what it does.
 *
 * Centred, short, and over the grid, so the prototypes stay the point of the page. "Continue with GitHub" is the only
 * way in, so it covers sign-up too (`goToLogin`). On a phone the two buttons stack, full width.
 *
 * The agent apps' logos drift beside the text from 768px, so the hero says "your agent" with the agents a visitor
 * knows. Under 768px there is no room beside it, so the same logos sit in a still row under the buttons. They are
 * marks, not links: the prompt works in every one of them.
 */
import { Button } from 'frappe-ui'
import AgentLogo from './AgentLogo.vue'
import GithubMark from './GithubMark.vue'
import SketchLogo from './SketchLogo.vue'
import { agentApps, agents } from '../agents'
import { goToLogin } from '../store'

// The title font, loaded once from Google Fonts. Only the 500 weight is asked for. Georgia stands in until it lands,
// and for good if it never does.
const FONT_LINK = 'newsreader-500'
if (!document.getElementById(FONT_LINK)) {
  const link = document.createElement('link')
  link.id = FONT_LINK
  link.rel = 'stylesheet'
  link.href = 'https://fonts.googleapis.com/css2?family=Newsreader:wght@500&display=swap'
  document.head.appendChild(link)
}

// From 1024px the logos sit a fixed distance from the 560px text column, not a share of the screen, so they stay close
// to the words at any width: the top pair 48px from it, the lower pair 64px. Half the column (280px), the gap and the
// 32px logo box (size-8) make 360px and 376px from the middle. From 768 to 1023 the column leaves less room than that,
// so they sit 3% in from the edges.
const floating = [
  {
    app: agents.claude,
    place: 'md:grid md:left-[3%] md:top-16 lg:left-[calc(50%-360px)]',
    size: 'size-8',
    period: '8s',
    phase: '0s',
  },
  {
    app: agents.cursor,
    place: 'md:grid md:right-[3%] md:top-16 lg:right-[calc(50%-360px)]',
    size: 'size-7',
    period: '9.5s',
    phase: '-3s',
  },
  {
    app: agents.copilot,
    place: 'md:grid md:right-[3%] md:top-[200px] lg:right-[calc(50%-376px)]',
    size: 'size-7',
    period: '6.5s',
    phase: '-2.5s',
  },
  {
    app: agents.codex,
    place: 'md:grid md:left-[3%] md:top-[200px] lg:left-[calc(50%-376px)]',
    size: 'size-8',
    period: '8.5s',
    phase: '-6s',
  },
]
</script>

<template>
  <section class="relative px-3 py-12 text-center sm:px-5 sm:py-16">
    <span
      v-for="spot in floating"
      :key="spot.app.name"
      :aria-label="`Works with ${spot.app.name}`"
      class="agent-drift absolute hidden size-8 place-items-center text-ink-gray-3 dark:text-ink-gray-4"
      :class="spot.place"
      role="img"
      :style="{ animationDuration: spot.period, animationDelay: spot.phase }"
      :title="`Works with ${spot.app.name}`"
    >
      <AgentLogo :class="spot.size" :svg="spot.app.logo" />
    </span>

    <SketchLogo class="mx-auto mb-4 size-10" />
    <h1 class="hero-title text-3xl-semibold text-ink-gray-8">Design with your agent</h1>
    <p class="mx-auto mt-2 max-w-[560px] text-balance text-p-base text-ink-gray-6">
      A design tool for the agents you already use, made for
      <br class="hidden sm:inline" />
      comparing, commenting and collaborating.
    </p>
    <div class="mt-5 flex flex-col justify-center gap-2 sm:flex-row">
      <Button theme="gray" variant="solid" @click="goToLogin('feed_hero')">
        <template #prefix><GithubMark class="size-4" /></template>
        Continue with GitHub
      </Button>
      <Button label="See features" theme="gray" variant="outline" route="/features" />
    </div>

    <div class="mt-6 flex justify-center gap-4 md:hidden">
      <span
        v-for="app in agentApps"
        :key="app.name"
        :aria-label="`Works with ${app.name}`"
        class="size-5 text-ink-gray-3 dark:text-ink-gray-4"
        role="img"
        :title="`Works with ${app.name}`"
      >
        <AgentLogo class="size-full" :svg="app.logo" />
      </span>
    </div>
  </section>
</template>

<style scoped>
.hero-title {
  font-family: Newsreader, Georgia, 'Times New Roman', serif;
  font-size: 24px;
  /* The old line box (27px), so the gap to the sub line does not move. */
  line-height: 27px;
  font-style: normal;
  font-weight: 500;
  letter-spacing: -0.01em;
}

.agent-drift {
  animation: agent-drift ease-in-out infinite;
}

@keyframes agent-drift {
  0%,
  100% {
    transform: translate(0, 0);
  }
  33% {
    transform: translate(3px, -4px);
  }
  66% {
    transform: translate(-3px, 2px);
  }
}

@media (prefers-reduced-motion: reduce) {
  .agent-drift {
    animation: none;
  }
}
</style>

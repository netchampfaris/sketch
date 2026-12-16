<script setup lang="ts">
// The heart: a feed card's (frontend/src/components/FeedCard.vue) and the Viewer toolbar's (runtime/shell/Toolbar.vue).
//
// A bare heart with the count beside it, hidden at 0: no button background, the outline darkens on hover. Liked is the heart filled in red; not liked
// is its outline in grey. The owner's own heart shows the count and cannot be pressed ("Your prototype"). A Guest's
// press asks the caller to sign them in (`signIn`), which brings them back to the same page.
//
// The heart is drawn inline, not as the `lucide-heart` class: that class is a mask, and a mask cannot be filled.
// The path is lucide's own.
import { computed, onBeforeUnmount, ref } from 'vue'
import { Tooltip, toast } from 'frappe-ui'
import { LIKE_FAILED, formatLikes, likeLabel, likeToggle, type LikeState } from './likes'

const props = withDefaults(
  defineProps<{
    state: LikeState
    own: boolean
    guest: boolean
    send: (like: boolean) => Promise<LikeState>
    size?: 'xs' | 'sm'
  }>(),
  { size: 'sm' },
)
const emit = defineEmits<{ signIn: [] }>()

const count = computed(() => formatLikes(props.state.like_count))
const label = computed(() => likeLabel(props.state, props.own))
// One toggle per state object: a list that reloads hands the same card a fresh row, and the toggle must flip that one.
const toggle = computed(() => likeToggle(props.state, (like) => props.send(like), () => toast.error(LIKE_FAILED)))

// The animation on a press. Liking pops the heart with a slight overshoot, rings it and throws six small sparks;
// unliking only dips it. `burst` restarts the keyframes on every like (it keys the sparks). Reduced motion keeps it
// all still (the media query in the style block).
const motion = ref<'' | 'like' | 'unlike'>('')
const burst = ref(0)
let popTimer: number | undefined
const SPARKS = [0, 60, 120, 180, 240, 300]

function press(): void {
  if (props.own) return
  if (props.guest) return emit('signIn')
  const liking = !props.state.liked
  motion.value = liking ? 'like' : 'unlike'
  if (liking) burst.value++
  window.clearTimeout(popTimer)
  popTimer = window.setTimeout(() => (motion.value = ''), 600)
  void toggle.value()
}

onBeforeUnmount(() => window.clearTimeout(popTimer))
</script>

<template>
  <Tooltip :text="own ? 'Your prototype' : ''" :disabled="!own" :hover-delay="400">
    <!-- A disabled button takes no hover, so the owner's tooltip sits on this wrapper, which also takes the focus. -->
    <span class="inline-flex" :tabindex="own ? 0 : undefined">
      <button
        type="button"
        :disabled="own"
        :aria-label="label"
        :aria-pressed="own ? undefined : state.liked"
        class="group inline-flex items-center gap-1 rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-outline-gray-3 disabled:cursor-default"
        :class="size === 'xs' ? 'h-6' : 'h-7'"
        @click="press"
      >
        <span class="relative inline-flex size-4 shrink-0">
        <span v-if="motion === 'like'" :key="burst" class="like-burst pointer-events-none absolute inset-0" aria-hidden="true">
          <span class="like-ring" />
          <span
            v-for="deg in SPARKS"
            :key="deg"
            class="like-spark"
            :style="{ '--deg': `${deg}deg` }"
          />
        </span>
        <svg
          class="size-4 shrink-0 transition-colors duration-150 ease-out"
          :class="[
            motion === 'like' ? 'like-pop' : motion === 'unlike' ? 'like-dip' : '',
            state.liked ? (own ? 'text-ink-red-5' : 'text-ink-red-5 group-hover:text-ink-red-6') : own ? 'text-ink-gray-5' : 'text-ink-gray-5 group-hover:text-ink-gray-8',
          ]"
          viewBox="0 0 24 24"
          :fill="state.liked ? 'currentColor' : 'none'"
          stroke="currentColor"
          stroke-width="1.5"
          stroke-linecap="round"
          stroke-linejoin="round"
          aria-hidden="true"
        >
          <path
            d="M2 9.5a5.5 5.5 0 0 1 9.591-3.676.56.56 0 0 0 .818 0A5.49 5.49 0 0 1 22 9.5c0 2.29-1.5 4-3 5.5l-5.492 5.313a2 2 0 0 1-3 .019L5 15c-1.5-1.5-3-3.2-3-5.5"
          />
        </svg>
        </span>
        <span v-if="count" class="text-sm tabular-nums" :class="own ? 'text-ink-gray-5' : 'text-ink-gray-6'">{{ count }}</span>
      </button>
    </span>
  </Tooltip>
</template>

<style scoped>
.like-pop {
  animation: like-pop 450ms ease-out;
}
.like-dip {
  animation: like-dip 200ms ease-out;
}
.like-ring {
  position: absolute;
  inset: 0;
  border-radius: 9999px;
  border: 2px solid var(--ink-red-4, #f87171);
  animation: like-ring 450ms cubic-bezier(0.22, 1, 0.36, 1) forwards;
}
.like-spark {
  position: absolute;
  left: 50%;
  top: 50%;
  width: 4px;
  height: 4px;
  margin: -2px 0 0 -2px;
  border-radius: 9999px;
  background: var(--ink-red-5, #ef4444);
  animation: like-spark 550ms cubic-bezier(0.22, 1, 0.36, 1) forwards;
}
@keyframes like-pop {
  0% { transform: scale(1); }
  25% { transform: scale(0.8); }
  60% { transform: scale(1.25); }
  100% { transform: scale(1); }
}
@keyframes like-dip {
  50% { transform: scale(0.85); }
}
@keyframes like-ring {
  0% { transform: scale(0.3); opacity: 0.9; }
  100% { transform: scale(1.8); opacity: 0; border-width: 0; }
}
@keyframes like-spark {
  0% { transform: rotate(var(--deg)) translateY(-6px) scale(0.4); opacity: 0; }
  20% { opacity: 1; }
  70% { transform: rotate(var(--deg)) translateY(-13px) scale(1); opacity: 1; }
  100% { transform: rotate(var(--deg)) translateY(-15px) scale(0.3); opacity: 0; }
}
@media (prefers-reduced-motion: reduce) {
  .like-pop, .like-dip { animation: none; }
  .like-burst { display: none; }
}
</style>

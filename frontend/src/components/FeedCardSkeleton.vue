<script setup lang="ts">
/**
 * A FeedCard while it loads: the first batch, and the cards a later batch is about to add.
 *
 * It repeats the loaded card's own height and margin classes and replaces only
 * the text, so the grid does not resize when the rows arrive. The blocks match
 * FeedCard.vue one for one: the picture, then the `h-7` and `h-5` rows. Change
 * a row here only with the matching row there.
 */
import { Skeleton } from 'frappe-ui'
</script>

<template>
  <div aria-hidden="true" data-feed-placeholder>
    <Skeleton class="aspect-[16/10] w-full rounded-6" />
    <div class="mt-3 flex h-7 items-center"><Skeleton class="h-4 w-40" /></div>
    <div class="flex h-5 items-center"><Skeleton class="h-3.5 w-56" /></div>
  </div>
</template>

<script setup>
// One route, two layouts: the phone page below 768px, the desktop page above.
import { useMediaQuery } from '@vueuse/core'
import Desktop from './TasksDesktop.vue'
import Phone from './TasksMobile.vue'

const wide = useMediaQuery('(min-width: 768px)')
</script>

<template>
  <Desktop v-if="wide" v-bind="$attrs" />
  <Phone v-else v-bind="$attrs" />
</template>

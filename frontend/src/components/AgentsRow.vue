<script setup lang="ts">
/** "Works with" under the connect card: three apps a person knows, then "and more". The prompt works in all of them. */
import AgentLogo from './AgentLogo.vue'
import { agentApps } from '../agents'

const examples = agentApps.slice(0, 3)
</script>

<template>
  <div class="text-p-xs text-ink-gray-5">
    <p>Works with any agent that can add an MCP server</p>
    <p class="mt-1.5 flex flex-wrap items-center gap-x-4 gap-y-1">
      <span v-for="app in examples" :key="app.name" class="inline-flex items-center gap-1.5 text-ink-gray-6">
        <AgentLogo class="size-3.5" :svg="app.logo" />
        {{ app.name }}
      </span>
      <span>and more</span>
    </p>
  </div>
</template>

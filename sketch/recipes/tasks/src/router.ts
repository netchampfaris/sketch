// The Runtime creates the router in hash mode. A prototype exports routes only.
import Tasks from './pages/Tasks.vue'

export default [
  { path: '/', component: Tasks },
  { path: '/tasks/:id', component: Tasks, props: true },
]

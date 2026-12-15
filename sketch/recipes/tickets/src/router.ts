// The Runtime creates the router in hash mode. A prototype exports routes only.
import TicketsDesktop from './pages/TicketsDesktop.vue'

export default [
  { path: '/', component: TicketsDesktop },
  { path: '/tickets/:id', component: TicketsDesktop, props: true },
]

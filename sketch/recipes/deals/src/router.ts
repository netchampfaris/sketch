// The Runtime creates the router in hash mode. A prototype exports routes only.
import Deals from './pages/Deals.vue'

export default [
  { path: '/', component: Deals },
  { path: '/deals/:id', component: Deals, props: true },
]

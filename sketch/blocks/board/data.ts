// Sample data for the board. Replace it with your app's records: each column
// needs `key`, `label` and `items`; `dot` colours the stage (a bg-surface-*-7 token).
import { reactive } from 'vue'

export const columns = reactive([
  { key: 'new', label: 'New', dot: 'bg-surface-gray-5', items: [
    { id: 'r1', title: 'Website refresh for Alder & Co', value: '$12,400', tag: 'Design', owner: 'Priya Nair', due: 'Fri' },
    { id: 'r2', title: 'Quarterly report layout', value: '$3,200', tag: 'Print', owner: 'Tom Berg', due: 'Next Mon' },
  ] },
  { key: 'review', label: 'In review', dot: 'bg-surface-amber-7', items: [
    { id: 'r3', title: 'Onboarding emails, round 2', value: '$5,800', tag: 'Copy', owner: 'Ana Lima', due: 'Yesterday', late: true },
  ] },
  { key: 'approved', label: 'Approved', dot: 'bg-surface-blue-7', items: [
    { id: 'r4', title: 'Trade show booth graphics', value: '$9,150', tag: 'Print', owner: 'Raj Patel', due: '12 Oct' },
    { id: 'r5', title: 'App store screenshots', value: '$2,000', tag: 'Design', owner: 'Priya Nair', due: '15 Oct' },
  ] },
  { key: 'done', label: 'Done', dot: 'bg-surface-green-7', items: [
    { id: 'r6', title: 'Logo cleanup', value: '$1,100', tag: 'Design', owner: 'Tom Berg', due: '2 Oct' },
  ] },
])

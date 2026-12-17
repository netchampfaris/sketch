// Sample content for the home block. Replace it with your app's: what each number
// counts and what its button does, the sections and their rows.
export const greeting = 'Good morning, Maya'

export const stats = [
  { label: 'Open tasks', value: 7, action: { label: 'View tasks', icon: 'lucide-list-checks' } },
  { label: 'Hours this week', value: '22h 30m', action: { label: 'Log time', icon: 'lucide-clock' } },
  { label: 'Overdue', value: 2, tone: 'red' as const, action: { label: 'Review', icon: 'lucide-alarm-clock' } },
]

export const sections = [
  {
    title: 'Needs your review',
    count: 14,
    viewAll: '/reviews',
    empty: 'Nothing needs you right now',
    rows: [
      { id: 1, title: 'Homepage copy, version 3', who: 'Priya Nair', meta: 'Priya Nair · Website refresh', right: 'Today', soon: true },
      { id: 2, title: 'Q4 budget for the events team', who: 'Tom Berg', meta: 'Tom Berg · Finance', right: 'Tomorrow', soon: true },
      { id: 3, title: 'New supplier contract', who: 'Ana Lima', meta: 'Ana Lima · Procurement', right: 'Fri' },
    ],
  },
  {
    title: 'Upcoming',
    rows: [
      { id: 4, title: 'Team offsite', icon: 'lucide-calendar', meta: 'Lisbon, 2 days', right: 'in 12 days' },
      { id: 5, title: 'Quarter closes', icon: 'lucide-flag', meta: 'Reports due', right: 'in 16 days' },
    ],
  },
  {
    title: 'Waiting on others',
    count: 5,
    viewAll: '/requests',
    rows: [
      { id: 6, title: 'Laptop replacement', icon: 'lucide-laptop', meta: 'With IT', right: 'Yesterday' },
      { id: 7, title: 'Travel reimbursement', icon: 'lucide-receipt', meta: 'With finance', right: '2 days ago' },
    ],
  },
]

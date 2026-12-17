// Sample queue. Replace it with your app's: groups by kind, each item with the facts
// that decide it and its actions (the first is the main one).
export const tabs = [
  { label: 'Needs you', value: 'todo' },
  { label: 'My requests', value: 'mine' },
]

export const groups = [
  {
    label: 'Approvals',
    items: [
      { id: 'a1', from: 'Priya Nair', kind: 'Purchase', title: 'Two laptops for the design team', preview: 'Two laptops, $3,840', right: 'Due in 2 days', urgent: true,
        facts: [{ label: 'Amount', value: '$3,840' }, { label: 'Budget left', value: '$1,200' }, { label: 'Needed by', value: '12 Oct' }], alert: 'Over budget by $2,640', note: 'The current ones are five years old and no longer get updates.' },
      { id: 'a2', from: 'Tom Berg', kind: 'Leave', title: '3 days off, 12 to 14 Oct', preview: '3 days, 12 to 14 Oct', right: 'Waiting 2d',
        facts: [{ label: 'Dates', value: '12–14 Oct' }, { label: 'Balance after', value: '9 days' }, { label: 'Team', value: 'No one else out' }] },
      { id: 'a3', from: 'Ana Lima', kind: 'Expense', title: 'Client dinner with Alder & Co', preview: 'Client dinner, $210', right: 'Waiting 1d',
        facts: [{ label: 'Amount', value: '$210' }, { label: 'Receipt', value: 'Attached' }, { label: 'Project', value: 'Website refresh' }] },
    ],
  },
  {
    label: 'Tasks',
    items: [
      { id: 't1', from: 'Raj Patel', kind: 'Review', title: 'Review the Q4 hiring plan', preview: 'Hiring plan, 6 roles', right: 'Fri', actions: ['Mark done', 'Ask a question'],
        facts: [{ label: 'Roles', value: '6' }, { label: 'Budget', value: '$540k' }, { label: 'Owner', value: 'Raj Patel' }] },
    ],
  },
]

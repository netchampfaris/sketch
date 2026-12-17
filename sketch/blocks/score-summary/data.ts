// Sample reviews of a supplier bid. Replace them with what your app rates:
// `criteria` names the rows, each review's `criteria` holds its scores in that order.
export const criteria = ['Price', 'Reliability', 'Support']
export const panel = ['Lena Ortiz', 'Sam Okafor', 'Mei Chen', 'Raj Patel']
export const reviews = [
  { name: 'Lena Ortiz', score: 4, verdict: 'Shortlist', when: '2 hours ago', criteria: [4, 3, 4], note: 'Clear delivery plan and the best rates on the northern routes.' },
  { name: 'Sam Okafor', score: 3, verdict: 'Shortlist', when: 'Yesterday', criteria: [4, 2, 3], note: 'Fine on price. Their support hours do not cover our night shift.' },
  { name: 'Mei Chen', score: 2, verdict: 'Reject', when: 'Yesterday', criteria: [3, 2, 3], note: 'Two late deliveries in the trial week.' },
]

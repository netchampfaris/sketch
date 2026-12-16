/**
 * The Reports page's words and numbers (`pages/ReportsScreen.vue`). Kept apart from the screen so `node --test` reads
 * them without a browser.
 *
 * Every count comes from `sketch.analytics.report` on the server, through `sketch.api.reports`. Nothing here counts:
 * it only turns two numbers into a share, a change, or a duration a person reads.
 */

/** One period the page offers. `0` is all time, which has no previous period to compare with. */
export type ReportDays = 7 | 30 | 90 | 0

export const PERIODS: { label: string; value: ReportDays }[] = [
  { label: '7 days', value: 7 },
  { label: '30 days', value: 30 },
  { label: '90 days', value: 90 },
  { label: 'All time', value: 0 },
]

export interface ReportSummary {
  visitors: number
  signed_in: number
  first_prototype: number
  came_back: number
}

export interface ReportSource {
  source: string
  visitors: number
  clicked: number
  signed_up: number
  prototype: number
}

export interface ReportTopViewed {
  title: string
  url: string
  owner: string
  opens: number
  viewers: number
}

export interface Report {
  days: ReportDays
  source: string | null
  visits_since: string
  summary: ReportSummary
  previous: ReportSummary | null
  funnel: { step: string; count: number }[]
  sources: ReportSource[]
  charts: {
    grain: 'day' | 'week'
    sources: string[]
    visitors: Record<string, string | number>[]
    people: { date: string; signups: number; first_prototypes: number }[]
  }
  median_minutes: number | null
  made_prototype: number
  stalled: number
  views: { owner: number; others: number; guests: number }
  top_viewed: ReportTopViewed[]
}

/** `part` as a whole-number share of `whole`, "12%". A share of nothing is "0%", never "NaN%". */
export function percent(part: number, whole: number): string {
  if (!whole) return '0%'
  const share = (part / whole) * 100
  // Under 1% but not zero reads "<1%": "0%" would say nobody did it.
  if (share > 0 && share < 1) return '<1%'
  return `${Math.round(share)}%`
}

/** What a card's change is measured against: "vs previous 7 days". Empty for all time, which has none. */
export function deltaCaption(days: ReportDays): string {
  return days ? `vs previous ${days} days` : ''
}

/** A card's change against the period before, or null when there is nothing to compare (all time). */
export function delta(key: keyof ReportSummary, report: Pick<Report, 'summary' | 'previous'>): number | null {
  return report.previous ? report.summary[key] - report.previous[key] : null
}

/**
 * A card's change against the period before, signed so it can't be read as a total: "+75", "−12", or null for no
 * change. `tone` colours it: up is good for every card on the page.
 */
export function change(diff: number | null): { text: string; tone: 'up' | 'down' | 'flat' } | null {
  if (diff === null) return null
  if (diff === 0) return { text: 'No change', tone: 'flat' }
  return diff > 0 ? { text: `+${diff}`, tone: 'up' } : { text: `−${Math.abs(diff)}`, tone: 'down' }
}

/** Minutes as a person says them: "under a minute", "42 min", "3 h 5 min", "2 days". "—" for no number. */
export function duration(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined) return '—'
  const whole = Math.round(minutes)
  if (whole < 1) return 'under a minute'
  if (whole < 60) return `${whole} min`
  if (whole < 48 * 60) {
    const hours = Math.floor(whole / 60)
    const rest = whole % 60
    return rest ? `${hours} h ${rest} min` : `${hours} h`
  }
  return `${Math.round(whole / (24 * 60))} days`
}

/**
 * How a stored source name reads. The server stores short lower-case names (`sketch.visits.normalise`); a person
 * reads the brand. `direct` is a typed address or a bookmark; `unknown` is a person whose first source was lost
 * (browsing before tracking began, or cookies cleared). A name not listed here starts with a capital, and a domain
 * keeps its own spelling.
 */
const SOURCE_NAMES: Record<string, string> = {
  direct: 'Direct',
  unknown: 'Not known',
  linkedin: 'LinkedIn',
  x: 'X',
  google: 'Google',
  github: 'GitHub',
  facebook: 'Facebook',
  instagram: 'Instagram',
  reddit: 'Reddit',
  hackernews: 'Hacker News',
  producthunt: 'Product Hunt',
  youtube: 'YouTube',
  slack: 'Slack',
  discord: 'Discord',
  bing: 'Bing',
  duckduckgo: 'DuckDuckGo',
}

export function sourceLabel(name: string): string {
  if (SOURCE_NAMES[name]) return SOURCE_NAMES[name]
  if (!name || name.includes('.')) return name
  return name[0].toUpperCase() + name.slice(1)
}

/** The two sources that name no place: drawn in greys, not chart colors. */
export const PLAIN_SOURCES = ['direct', 'unknown'] as const

/** The Source picker: everyone first, then every source seen in the period with its visitors, busiest first. */
export function sourceOptions(sources: ReportSource[], picked: string): { label: string; value: string; count?: number }[] {
  const options = [
    { label: 'All sources', value: '' },
    ...sources.map((row) => ({ label: sourceLabel(row.source), value: row.source, count: row.visitors })),
  ]
  // A source picked in a longer period may not appear in a shorter one; keep it listed so the picker still names it.
  if (picked && !sources.some((row) => row.source === picked)) options.push({ label: sourceLabel(picked), value: picked, count: 0 })
  return options
}

/** "16 Dec 2026" from "2026-12-16". */
export function longDate(iso: string): string {
  const [year, month, day] = iso.split('-').map(Number)
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
  return `${day} ${months[month - 1]} ${year}`
}

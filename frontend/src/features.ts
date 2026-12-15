/**
 * What Sketch does: the data behind /features, in the order of the README's Key Features.
 *
 * The README draws the same pictures from the same files, `sketch/public/images/features/<name>-<theme>.webp`, so a
 * recapture changes both. Keep the titles and lines word for word with the README; `features.test.ts` checks they
 * match. `width` and `height` are the light file's pixel size, so the page holds the picture's box before it loads.
 */

export interface Shot {
  /** The file name without the theme: `<name>-light.webp` and `<name>-dark.webp`. */
  name: string
  alt: string
  width: number
  height: number
}

export interface Feature {
  id: string
  title: string
  line: string
  shots: Shot[]
}

/** Bump when a picture is recaptured under the same name. Assets are cached for 12 hours. */
const IMAGES_VERSION = '2026-12-15'

export function imageUrl(name: string, theme: 'light' | 'dark'): string {
  return `/assets/sketch/images/features/${name}-${theme}.webp?v=${IMAGES_VERSION}`
}

export const features: Feature[] = [
  {
    id: 'live',
    title: 'Live prototypes',
    line: 'Real frappe-ui components and tokens, rendered in the browser and reloaded on every write your agent makes.',
    shots: [{ name: 'live', alt: 'A live prototype of a sales pipeline', width: 1588, height: 1026 }],
  },
  {
    id: 'variants',
    title: 'Variants and canvas',
    line: 'Ask for several options of one component, branch more from the one you like, and see the whole tree side by side on a canvas.',
    shots: [
      {
        name: 'canvas',
        alt: 'A tree of deal card options on the canvas, with Compact and Owner first branching into more options',
        width: 1588,
        height: 454,
      },
    ],
  },
  {
    id: 'states',
    title: 'States',
    line: "Your agent draws a component's Loading, Empty and Error states side by side on the canvas, and a page-wide state switches from the Demo pill, without asking again.",
    shots: [
      {
        name: 'states',
        alt: "A component's Default, Loading, Empty and Error states side by side on the canvas",
        width: 1588,
        height: 1209,
      },
    ],
  },
  {
    id: 'personas',
    title: 'Personas',
    line: 'Ask for each person who uses your app — an admin, an agent, a customer — and switch between their views from the Demo pill.',
    shots: [
      {
        name: 'personas',
        alt: 'The Demo pill open on a help desk, with its Role row switching the page between an agent and a customer',
        width: 1588,
        height: 1026,
      },
    ],
  },
  {
    id: 'comments',
    title: 'Comments',
    line: 'Pin a comment anywhere on the live page, reply, @mention people and resolve the thread.',
    shots: [{ name: 'comments', alt: 'Comment pins and an open thread on a prototype', width: 1588, height: 1026 }],
  },
  {
    id: 'notes',
    title: 'Notes and tweaks',
    line: 'Leave notes on elements for your agent, or select one with the Tweak tool and change its spacing, colours and radius in place, then copy it all as one prompt.',
    shots: [
      {
        name: 'notes',
        alt: 'Note mode: three note pins on a deal board, one open with text for the agent',
        width: 928,
        height: 982,
      },
      {
        name: 'tweak',
        alt: 'The Tweak tool: a deal card selected with its padding, fill and border changed',
        width: 928,
        height: 982,
      },
    ],
  },
  {
    id: 'sharing',
    title: 'Sharing',
    line: 'Invite editors by GitHub username, or turn on a public link that anyone can open read-only, without Sketch chrome.',
    shots: [{ name: 'share', alt: 'The Share dialog', width: 1500, height: 660 }],
  },
  {
    id: 'history',
    title: 'Version history',
    line: 'Every commit keeps the prompt that produced it. Restore any earlier version; a restore is recorded as a new version.',
    shots: [{ name: 'history', alt: 'The version history dialog', width: 1500, height: 740 }],
  },
]

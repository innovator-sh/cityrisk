import type { Config } from 'tailwindcss'

// Colour roles (wireframe v3): ink-navy surfaces, cobalt = interactive, ember = risk only,
// mint = risk removed, amber = threat bands. Values live in src/index.css as CSS variables so a
// light theme is a second variable block (src/index.css), not a rewrite (dark first, decided with the user).
// Opacity modifiers (`bg-good/15`) need the colour split into channels, which a plain CSS
// variable cannot do, so mix with transparent when Tailwind passes an alpha value.
// Tailwind passes `var(--tw-bg-opacity)` (not a number) when no modifier is written, so only a
// numeric alpha is mixed; anything else keeps the plain variable.
const v = (name: string): string =>
  (({ opacityValue }: { opacityValue?: string }) =>
    opacityValue === undefined || opacityValue.startsWith('var(') || opacityValue === '1'
      ? `var(--${name})`
      : `color-mix(in oklab, var(--${name}) ${Number(opacityValue) * 100}%, transparent)`) as unknown as string

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  darkMode: ['selector', '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        bg: v('bg'),
        scrim: v('scrim'),
        surface: v('surface'),
        surface2: v('surface2'),
        hover: v('hover'),
        line: v('line'),
        line2: v('line2'),
        ink: v('ink'),
        ink2: v('ink2'),
        ink3: v('ink3'),
        accent: v('accent'),
        'accent-bg': v('accent-bg'),
        risk: v('risk'),
        good: v('good'),
        warn: v('warn'),
        crit: v('crit'),
        sea: v('sea'),
        land: v('land'),
        feed: v('p-feed'),
        graph: v('p-graph'),
        model: v('p-model'),
        assumption: v('p-assume'),
        synthetic: v('p-synth'),
      },
      fontFamily: {
        sans: ['"IBM Plex Sans"', '"Segoe UI"', 'system-ui', 'sans-serif'],
      },
      borderRadius: { r1: '6px', r2: '10px', r3: '14px' },
      transitionTimingFunction: { out: 'cubic-bezier(.16, 1, .3, 1)' },
    },
  },
  plugins: [],
} satisfies Config

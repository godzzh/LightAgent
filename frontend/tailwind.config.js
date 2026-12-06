/** @type {import('tailwindcss').Config} */
export default {
  darkMode: 'class',
  content: ['./index.html', './src/**/*.{vue,js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        primary: 'rgb(var(--la-primary-rgb) / <alpha-value>)',
        'primary-press': 'var(--la-primary-pressed)',
        canvas: 'var(--la-canvas)',
        surface: 'var(--la-bg)',
        elevated: 'var(--la-bg-elevated)',
        subtle: 'var(--la-bg-subtle)',
        inset: 'var(--la-bg-inset)',
        ink: 'var(--la-text)',
        'ink-2': 'var(--la-text-2)',
        muted: 'var(--la-text-3)',
        line: 'var(--la-border)',
        'line-subtle': 'var(--la-border-subtle)',
        success: '#16A34A',
        warning: '#D97706',
        danger: '#DC2626',
        teal: '#0891B2',
        indigo: '#4F46E5',
        purple: '#9333EA',
      },
      fontFamily: {
        sans: [
          'Inter',
          '-apple-system',
          'BlinkMacSystemFont',
          'SF Pro Text',
          'PingFang SC',
          'Hiragino Sans GB',
          'Microsoft YaHei',
          'sans-serif',
        ],
        mono: ['SarasaMonoSC', 'SF Mono', 'JetBrains Mono', 'Menlo', 'Consolas', 'monospace'],
      },
      borderRadius: {
        panel: '10px',
        card: '10px',
        group: '10px',
        block: '6px',
        control: '6px',
      },
      boxShadow: {
        card: 'var(--la-shadow-card)',
        float: 'var(--la-shadow-float)',
        press: 'inset 0 1px 2px rgba(0,0,0,0.06)',
      },
      transitionTimingFunction: {
        ios: 'cubic-bezier(0.22, 1, 0.36, 1)',
      },
      spacing: {
        4.5: '1.125rem',
        13: '3.25rem',
      },
    },
  },
  plugins: [],
}

/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: {
          950: '#070B10',
          900: '#0B0F14',
          850: '#0F151D',
          800: '#111821',
          700: '#182230',
          600: '#223041',
          500: '#2E3F52',
        },
        mist: {
          100: '#E6EDF3',
          300: '#9BA9B8',
          500: '#6B7A8C',
        },
        signal: {
          200: '#B8F3E8',
          300: '#5CCEB9',
          400: '#3FB9A4',
          500: '#2E8F7E',
        },
      },
      fontFamily: {
        sans: ['"Source Sans 3"', '"Source Sans Pro"', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      boxShadow: {
        panel: '0 1px 0 0 rgba(255,255,255,0.04) inset, 0 24px 60px -32px rgba(0,0,0,0.9)',
        glow: '0 0 0 1px rgba(92,206,185,0.28), 0 0 42px -12px rgba(92,206,185,0.3)',
      },
      keyframes: {
        'fade-up': {
          '0%': { opacity: '0', transform: 'translateY(8px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        'pulse-dot': {
          '0%,100%': { opacity: '1', transform: 'scale(1)' },
          '50%': { opacity: '0.45', transform: 'scale(0.82)' },
        },
      },
      animation: {
        'fade-up': 'fade-up 240ms ease-out both',
        'pulse-dot': 'pulse-dot 2.4s ease-in-out infinite',
      },
    },
  },
  plugins: [require('tailwindcss-animate')],
}

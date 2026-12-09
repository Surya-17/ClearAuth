/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'monospace'],
      },
      keyframes: { flash: { '0%': { backgroundColor: 'rgb(254 240 138)' }, '100%': { backgroundColor: 'transparent' } } },
      animation: { flash: 'flash 1.6s ease-out' },
    },
  },
  plugins: [],
}

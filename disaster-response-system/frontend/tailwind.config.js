/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: {
          900: '#0a0f1a',
          800: '#0f172a',
          700: '#1a2035',
          600: '#1e293b',
          500: '#2d3748',
        },
        danger: '#ef4444',
        warning: '#f59e0b',
        safe: '#22c55e',
        human: '#f97316',
      },
    },
  },
  plugins: [],
}

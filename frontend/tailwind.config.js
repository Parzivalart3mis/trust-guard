/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: {
          50: '#eff6ff',
          100: '#dbeafe',
          200: '#bfdbfe',
          300: '#93c5fd',
          400: '#60a5fa',
          500: '#3b82f6',
          600: '#2563eb',
          700: '#1d4ed8',
          800: '#1e40af',
          900: '#1e3a8a',
        },
        severity: {
          P0: '#dc2626',
          P1: '#ea580c',
          P2: '#ca8a04',
          P3: '#16a34a',
          P4: '#0891b2',
        },
        category: {
          csam: '#7c2d12',
          violence: '#991b1b',
          hate: '#9a3412',
          harassment: '#c2410c',
          fraud: '#b45309',
          spam: '#65a30d',
          ip: '#0d9488',
          other: '#4b5563',
        },
      },
    },
  },
  plugins: [],
}

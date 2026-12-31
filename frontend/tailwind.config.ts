import type { Config } from 'tailwindcss';

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        brand: {
          50: '#EEEAFE',
          100: '#E1DCFB',
          200: '#C8BFF7',
          300: '#AD9EF0',
          400: '#927CEB',
          500: '#8068E8',
          600: '#7257E8',
          700: '#5E45D6',
          800: '#4B36B9',
          900: '#352681',
        },
        violet: {
          50: '#F3F0FE',
          100: '#E8E2FC',
          200: '#D2C7F8',
          300: '#B9A8F2',
          400: '#9B83EB',
          500: '#8068E8',
          600: '#7257E8',
          700: '#5E45D6',
          800: '#4B36B9',
          900: '#352681',
        },
        navy: {
          950: '#0B1020',
          900: '#111A32',
          800: '#192440',
          700: '#24304D',
        },
        paper: {
          DEFAULT: '#F7F8FC',
          warm: '#FAFAFD',
        },
        ink: {
          DEFAULT: '#182033',
          muted: '#5C6478',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
      },
    },
  },
  plugins: [],
} satisfies Config;

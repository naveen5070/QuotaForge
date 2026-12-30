/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,jsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        navy: {
          900: "#0B1220",
          800: "#111C31",
          700: "#192844",
        },
      },
    },
  },
  plugins: [],
};

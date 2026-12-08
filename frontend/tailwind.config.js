import preset from "./src/shared/tailwind-preset.js";

/** @type {import('tailwindcss').Config} */
export default {
  presets: [preset],
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        cyan: "rgb(var(--info) / <alpha-value>)",
        violet: "rgb(var(--pending) / <alpha-value>)",
      },
      fontFamily: {
        sans: ["'Inter Variable'", "Inter", "ui-sans-serif", "system-ui", "sans-serif"],
        display: ["'Space Grotesk Variable'", "'Space Grotesk'", "'Inter Variable'", "sans-serif"],
        mono: ["'JetBrains Mono Variable'", "'JetBrains Mono'", "ui-monospace", "Consolas", "monospace"],
      },
      boxShadow: {
        glow: "0 0 0 1px rgb(57 139 255 / 0.35), 0 8px 32px -8px rgb(57 139 255 / 0.45)",
        "glow-cyan": "0 0 0 1px rgb(55 213 242 / 0.3), 0 8px 28px -10px rgb(55 213 242 / 0.4)",
      },
      transitionTimingFunction: { out: "cubic-bezier(0.22, 1, 0.36, 1)" },
    },
  },
};

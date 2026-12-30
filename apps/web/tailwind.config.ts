import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "var(--bg-canvas)",
        surface: "var(--bg-surface)",
        card: "var(--bg-card)",
        panel: "var(--bg-panel)",
        "panel-elevated": "var(--bg-panel-elevated)",
        "panel-border": "var(--border-panel)",
        "panel-ink": "var(--ink-panel)",
        "panel-muted": "var(--ink-panel-muted)",
        border: "var(--border-hairline)",
        "border-strong": "var(--border-strong)",
        ink: "var(--ink-primary)",
        "ink-muted": "var(--ink-muted)",
        "ink-subtle": "var(--ink-subtle)",
        lime: "var(--accent-lime)",
        "lime-hover": "var(--accent-lime-hover)",
        "lime-ink": "var(--accent-lime-ink)",
      },
      fontFamily: {
        sans: [
          "\"Space Grotesk\"",
          "\"Inter\"",
          "-apple-system",
          "BlinkMacSystemFont",
          "\"Segoe UI\"",
          "sans-serif",
        ],
        mono: [
          "\"JetBrains Mono\"",
          "\"IBM Plex Mono\"",
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "monospace",
        ],
      },
      borderRadius: {
        panel: "4px",
        control: "3px",
      },
    },
  },
  plugins: [],
};

export default config;

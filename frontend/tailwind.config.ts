import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: "#172026",
        steel: "#425466",
        mist: "#eef3f6",
        signal: "#0f766e",
        amberline: "#b45309"
      }
    }
  },
  plugins: []
};

export default config;


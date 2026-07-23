import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// SPA served from the repo's viewer/public (holds the pre-built dataset clips).
export default defineConfig({
  plugins: [react()],
  server: { port: 3000 },
});

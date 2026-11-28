import { defineConfig } from "vite";
import { fileURLToPath } from "node:url";
export default defineConfig({
  publicDir: fileURLToPath(new URL("../design/assets", import.meta.url)),
  server: { fs: { allow: [fileURLToPath(new URL("..", import.meta.url))] } },
});

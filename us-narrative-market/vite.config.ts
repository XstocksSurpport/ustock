import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import obfuscatorPlugin from "rollup-plugin-obfuscator";

export default defineConfig(({ mode }) => ({
  plugins: [
    react(),
    mode === "production" &&
      obfuscatorPlugin({
        global: false,
        options: {
          compact: true,
          simplify: true,
          stringArray: true,
          stringArrayEncoding: ["base64"],
          stringArrayThreshold: 0.7,
          identifierNamesGenerator: "hexadecimal",
          renameGlobals: false,
          controlFlowFlattening: false,
          deadCodeInjection: false,
          selfDefending: false,
          debugProtection: false,
          transformObjectKeys: false,
        },
      }),
  ].filter(Boolean),
  build: {
    sourcemap: false,
    minify: "terser",
    terserOptions: {
      compress: {
        drop_console: true,
        drop_debugger: true,
      },
      format: {
        comments: false,
      },
    },
    rollupOptions: {
      output: {
        entryFileNames: "assets/[hash].js",
        chunkFileNames: "assets/[hash].js",
        assetFileNames: "assets/[hash][extname]",
      },
    },
  },
  server: {
    port: 5173,
    host: "127.0.0.1",
    strictPort: true,
    open: true,
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8000",
        changeOrigin: false,
      },
      "/chart-cache": {
        target: "http://127.0.0.1:8000",
        changeOrigin: false,
      },
    },
  },
}));

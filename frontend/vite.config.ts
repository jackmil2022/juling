import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";
import path from "path";

export default defineConfig({
    plugins: [react(), tailwindcss()],
    resolve: {
        alias: { "@": path.resolve(import.meta.dirname, "src") },
        extensions: [".mjs", ".mts", ".ts", ".tsx", ".js", ".jsx", ".json"],
    },
    server: {
        host: "0.0.0.0",
        port: 5173,
        proxy: {
            "/api": {
                target: process.env.JULING_BACKEND_URL || "http://127.0.0.1:1241",
                changeOrigin: true,
            },
            "/mcp": {
                target: process.env.JULING_BACKEND_URL || "http://127.0.0.1:1241",
                changeOrigin: true,
            },
            "/agent-installation-guide.md": {
                target: process.env.JULING_BACKEND_URL || "http://127.0.0.1:1241",
                changeOrigin: true,
            },
        },
    },
    build: {
        outDir: "dist",
        emptyOutDir: true,
        rolldownOptions: {
            output: {
                strictExecutionOrder: true,
                codeSplitting: {
                    groups: [
                        {
                            name: "vendor",
                            test: /node_modules/,
                            minSize: 100_000,
                            maxSize: 450_000,
                            priority: 10,
                        },
                    ],
                },
            },
        },
    },
});

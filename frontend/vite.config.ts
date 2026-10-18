import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    watch: {
      // 编辑器/工具的「原子保存」会在同目录临时目录里写 App.tsx.tmp，chokidar 对该文件
      // watch 时可能抛 EBUSY（resource busy or locked）并让 dev server 直接退出，
      // 因此忽略此类临时残留（node_modules/.git 为 Vite 默认忽略项，这里显式保留）。
      ignored: ['**/node_modules/**', '**/.git/**', '**/.*.tmpdir/**', '**/*.tmp'],
    },
    proxy: {
      // 后端 FastAPI（localhost:8000），避免 CORS
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      // 后端静态资源：TTS 音频缓存、后台后台上传的素材图片/音视频
      // （诗词独立音轨、讲解音轨、A06 上传素材均返回 /static/... 地址）
      '/static': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
      '/health': {
        target: 'http://localhost:8000',
        changeOrigin: true,
      },
    },
  },
  // 生产构建：按依赖分组拆包，避免单一 1.3MB 主包（three/drei 单独成块，便于长缓存）
  build: {
    rollupOptions: {
      output: {
        manualChunks: {
          three: ['three'],
          r3f: ['@react-three/fiber', '@react-three/drei'],
          react: ['react', 'react-dom'],
        },
      },
    },
  },
  // 说明：/videos 与 /subtitles 由前端自身提供（frontend/public 下），
  // 生产部署时需把 /api 与 /static 反向代理到后端，其余静态资源由 Web 服务器/Nginx 直接返回。
})

import { defineConfig, mergeConfig } from 'vitest/config'
import viteConfig from './vite.config.ts'

export default mergeConfig(viteConfig, defineConfig({
  test: { environment: 'happy-dom', setupFiles: ['./tests/setup.ts'], globals: true, include: ['tests/**/*.test.ts'] },
}))

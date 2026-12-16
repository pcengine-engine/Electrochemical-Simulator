import { defineConfig, loadEnv } from 'vite';
import tailwind from '@tailwindcss/vite';
import { gateway } from './server.mjs';

export default defineConfig(({mode}) => {
  const env = {...loadEnv(mode, process.cwd(), 'PHYSIMESH_'), ...process.env};
  return {
    plugins: [tailwind(), {name:'beta-gateway', configureServer(server) {
      server.middlewares.use(gateway(env));
    }}],
    server: {fs: {allow: [process.cwd(), '../examples/generalized']}}
  };
});

import { defineConfig } from 'vite';
import react from '@vitejs/plugin-react';
import { nodePolyfills } from 'vite-plugin-node-polyfills';

// amazon-cognito-identity-js uses Node globals (Buffer, process) that browsers
// do not have; this plugin provides them in both dev and the production build.
export default defineConfig({
  plugins: [react(), nodePolyfills()],
});

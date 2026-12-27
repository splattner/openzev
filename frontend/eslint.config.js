import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import tseslint from 'typescript-eslint'
import { defineConfig, globalIgnores } from 'eslint/config'

export default defineConfig([
  globalIgnores(['dist', 'src/types/generated/openapi']),
  {
    files: ['scripts/*.mjs'],
    extends: [js.configs.recommended],
    languageOptions: { globals: { ...globals.node, ...globals.browser } },
  },
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      js.configs.recommended,
      tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    rules: {
      'react-hooks/set-state-in-effect': 'off',
      'react-refresh/only-export-components': 'off',
      '@typescript-eslint/no-explicit-any': 'off',
      'no-restricted-imports': ['error', {
        paths: [
          {
            name: 'zod',
            message: 'Import z from lib/zod to run without dynamic code under the browser policy.',
          },
          {
            // SPEC-2026-10-ui-patterns §7.4: one class mapping for every tab strip.
            name: '@mantine/core',
            importNames: ['Tabs'],
            message: 'Use AppTabs from components/AppTabs, which applies the app-tabs class mapping.',
          },
          {
            // SPEC-2026-10-ui-patterns §5 rule C: no overlay drawers.
            name: '@mantine/core',
            importNames: ['Drawer'],
            message: 'A detail beside a list uses DetailPane; one with no list is a FormModal or an inline section.',
          },
        ],
      }],
    },
    languageOptions: {
      ecmaVersion: 2020,
      globals: globals.browser,
    },
  },
  {
    // The wrappers themselves import the underlying libraries.
    files: ['src/components/AppTabs.tsx', 'src/lib/zod.ts'],
    rules: { 'no-restricted-imports': 'off' },
  },
])

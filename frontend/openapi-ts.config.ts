import { defineConfig } from '@hey-api/openapi-ts'

export default defineConfig({
    input: '../backend/openapi.yaml',
    output: 'src/types/generated/openapi',
    plugins: ['@hey-api/typescript'],
    // DRF already supplies separate request and response components.
    parser: { transforms: { readWrite: false } },
    logs: { file: false },
})

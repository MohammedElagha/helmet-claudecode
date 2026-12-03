# Frontend profile

Applies to React, Vue, Svelte, Angular, Next/Nuxt/Astro and similar. Read the framework from `package.json`.

## Review traps
- XSS: `dangerouslySetInnerHTML`, `v-html`, `{@html}`, `innerHTML`, unsanitized markdown; tokens in `localStorage`.
- State and effects: stale closures, missing dependency arrays, effect loops, uncontrolled subscriptions not cleaned up.
- Rendering cost: large lists without virtualization/pagination, unmemoized heavy computation, oversized bundles, unoptimized images, layout shift.
- Accessibility basics: semantic elements, labels, keyboard focus, contrast, alt text.
- Client-side checks are UX only; the server must re-validate.

## Testing
Unit/component tests with the project's runner (Vitest/Jest + Testing Library). Browser end-to-end with Playwright/Cypress only if already configured.

## Performance
`bench.mjs` collects lab TTFB/FCP/LCP/CLS and long tasks through Playwright (optional dependency; NOT MEASURED when absent).

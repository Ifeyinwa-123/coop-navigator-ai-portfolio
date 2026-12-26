# Co-op Navigator AI portfolio

This public static exhibit presents selected results from the recorded Harbour Labs [synthetic browser verification](../../docs/requirements.md#synthetic-browser-verification). The dashboard uses the live project's compass artwork, colors and card patterns adapted to semantic HTML. Its architecture and project dialogs contain self-contained documentation. No runtime import from the live workspace is needed.

The scenario is fictional. The live test used a two-page synthetic PDF, a saved software testing co-op posting and a January 9, 2027 deadline. The test record IDs, account details, original PDF file and private configuration are omitted. The text and trace predate the subsequent grounding improvements. Timings represent a single historical run, not a performance guarantee.

## Run locally

From the repository root in Windows PowerShell with Node 24, npm and Python 3 installed:

```powershell
Set-Location apps/demo
npm.cmd ci --ignore-scripts
npm.cmd run build
npm.cmd run preview
```

Open http://127.0.0.1:4173/ and stop the preview with Ctrl+C. No environment file, keys, live backend or account are needed.

## Verify

With Google Chrome installed, from apps/demo:

```powershell
npm.cmd run lint
npm.cmd run typecheck
npm.cmd run build
npm.cmd test
```

The browser test serves the export on an ephemeral loopback port under /portfolio/. It fails on unexpected requests, page errors, horizontal overflow or automated WCAG A/AA violations in the tested states. Axe and Playwright are development tools only. To capture screenshots, set `$env:DEMO_SHOTS = Join-Path $env:TEMP 'coop-public-demo'` before testing. Manual keyboard, screen-reader and cross-browser evaluation remain useful.

## Publish only the static export

Use apps/demo as the site root, Node 24, and the build command `npm ci --ignore-scripts && npm run build`. Include development dependencies during the build. Publish **dist** only. For a manual upload, copy the contents of apps/demo/dist into a public directory with index.html at its root. Serve over HTTPS with standard HTML, JavaScript and CSS MIME types. Relative paths support subdirectories. No server runtime, environment settings, rewrites, analytics scripts or form handlers are required.

The three public files are index.html, style.css and demo.js. Keep the source tree, configuration, tests, screenshots, live apps and node_modules outside the public directory. Use a separate origin from the restricted application. Disable host-added trackers or data collection features and check the host's access-log policies separately. The page's content security policy disallows connections and form submissions. Checklist progress exists only in the current document.

## Restricted system

The [real application](../../README.md) uses Next.js, authenticated FastAPI routes, LangGraph, hosted PostgreSQL and an AI provider. Its operational and privacy requirements are independent of this exhibit. See the [architecture](../../docs/architecture.md) and [agent design](../../docs/agents.md). Never copy a real student record or production environment file into the public build.

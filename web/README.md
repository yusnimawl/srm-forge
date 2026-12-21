# Web development

Use Node.js 26 or newer and the [Python setup](../README.md#development).
Run these commands from the repository root.

```bash
npm --prefix web ci
npm --prefix web run dev
```

Run `srmweb` in a second terminal with the virtual environment active.
Vite proxies `/api` to `127.0.0.1:8000`. The production build goes in
`web/dist/`, served by FastAPI.

After changing the API, regenerate the schema and inspect both diffs.

```bash
python -m srmweb.openapi web/openapi.json
npm --prefix web run gen:api
git diff -- web/openapi.json web/src/api/schema.ts
```

Run `npm --prefix web test` and `npm --prefix web run build` before delivery.

## Shape explorer

Open `/shapes` after login. The read-only `/api/shape-study` route reads
`runs/shape-lab/current.json` or the configured `SRMWEB_SHAPE_REPORT`.
The [offline screen](../docs/validation/shape-lab/summary.md) publishes
snapshots by atomic rename. The page starts no solver or web jobs.

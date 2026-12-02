# Frontend agent notes

BigBucks uses a custom Factory-inspired visual system. Do not add Astryx, generated themes, StyleX, Recharts, demo credentials, mock market data, or decorative marketing UI.

Interactive controls use `@ui-sdk/react` where behavior is complex. Before using ui-sdk, follow the `ui-sdk` skill if installed and read `node_modules/@ui-sdk/react/docs/llms.txt` plus the relevant component page. Import components from their per-component entries and style only the existing Factory tokens in `src/styles.css`.

Verification: run `npm run lint` and `npm run build` from this directory.

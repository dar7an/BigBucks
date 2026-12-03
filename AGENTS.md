# BigBucks agent notes

BigBucks is a production-oriented paper-trading app, not a brokerage. Preserve truthful market-data semantics, integer cents/micro-share arithmetic, append-only ledger behavior, and the Factory-inspired visual system: warm neutrals, sharp corners, hairline borders, compact hierarchy, restrained color, and no decorative marketing UI.

Before editing domain behavior, read `GLOSSARY.md` and relevant ADRs in `docs/adr/`. Before editing the frontend, read `frontend/AGENTS.md`. Before changing API behavior, keep `docs/api.md`, backend tests, and the frontend response decoders in the same change.

Verification is authoritative in CI: backend Ruff/format/mypy/pytest/coverage/pip-audit and frontend lint/test/build/npm audit. Run the narrowest relevant check while working and the full required checks before finishing.

## Agent skills

### Issue tracker

Issues are tracked in this repository's GitHub Issues with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The canonical default labels are used unchanged: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, and `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

This is a single-context repository: one root `GLOSSARY.md` plus ADRs in `docs/adr/`. See `docs/agents/domain.md`.

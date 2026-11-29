# Kira

Self-hosted expressive voice assistant. uv workspace, Python 3.11.

- Design: `docs/superpowers/specs/2026-11-28-voice-assistant-design.md`
- Module map and plans: `docs/superpowers/plans/2026-11-29-00-module-index.md`
- `contracts/` (`va_contracts`): shared pydantic models, including the hub API contract

```
uv run pytest contracts
uv run ruff check contracts
```

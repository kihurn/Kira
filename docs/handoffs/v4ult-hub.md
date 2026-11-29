# Handoff prompt: V4ULT builds Kira's knowledge hub

Paste everything below the line into the V4ULT chat.

---

You are taking on a new job for V4ULT: become the **knowledge hub** for Kira, my self-hosted voice assistant, and for future AI agents. Kira's own repo is private at `https://github.com/kihurn/Kira` (local copy: `C:\Users\User\Projects\Kira`). You do not edit that repo.

## Read first (in the Kira repo)
1. `docs/superpowers/specs/2026-11-28-voice-assistant-design.md`: sections **7** (hub), **12** (memory writes, vault and sync, access) and **13** (latest decisions, which override older text).
2. `docs/superpowers/plans/2026-11-29-m2-vault-hub.md`: the original hub plan. It assumed Python and FastAPI. **You may change the stack. You may not change the behaviour, the gates or the contract.**
3. `contracts/src/va_contracts/hub.py`, once Kira's M0 merges. It is the source of truth for routes, JSON shapes and auth. Until it lands, use the M0 plan (`docs/superpowers/plans/2026-11-29-m0-contracts.md`, Task 2) as the contract.

## Non-negotiable requirements
- **Where it runs:** 24/7 on my laptop, the laptop over SSH (host and user in the git-ignored `LOCAL.md`) (Linux Mint, i5-1135G7, 16 GB, no usable GPU). The current V4ULT_Server is a Windows `pocketbase.exe` on my desktop, so the hub is a new deployment on the laptop (systemd, restart always).
- **Source of truth:** a plain **Obsidian Markdown vault** on the laptop. The database is only an index and can always be rebuilt from the vault.
- **Vault layout and note conventions:** exactly as spec 7.1, including `Assistant/Profile.md`, `Assistant/Memory/{People,Places,Preferences,Events}/`, `Assistant/Sessions/YYYY/MM/`, `Assistant/Lexicon.md` and `Assistant/Changelog.md`.
- **Single write path:** agents never write vault files. All writes go through the write API, which:
  - merges facts without duplicates (case and trailing period ignored)
  - writes atomically (temp file and rename)
  - appends one Changelog line per change
  - defers merging into any file a human edited in the last 5 s, and retries later
  - sanitizes entity names so they can't escape their folder
- **Sync:** I edit the vault in Obsidian on my desktop through **Syncthing**, not OneDrive. The watcher is debounced at 2 s and ignores `.syncthing.*`, `~syncthing~*`, `*.sync-conflict-*`, `.obsidian/**`, `.trash/**` and non-`.md` files.
- **Search:** hybrid keyword plus vector, fused with RRF (k=60), with an optional type filter and optional one-hop `[[link]]` expansion. CPU embeddings, bge-small class. No reranker. **p95 < 50 ms measured from the desktop**, on a 2,000-note synthetic vault.
- **API:** REST under `/v1`, with exactly the `ENDPOINTS` in the contract. Every route except `GET /v1/health` requires `Authorization: Bearer <token>` and returns 401 otherwise.
- **MCP:** same operations over the **streamable HTTP** transport, with the same token. LAN only, never exposed outside it.
- **Contract test:** build an automated test that checks your REST responses against the JSON shapes in `va_contracts.hub`. Kira will run it too.
- **Contract changes:** if you need one, stop and write it up for me to pass to Kira's project manager. Don't work around it.
- **Git:** no AI attribution lines in commits or PRs. Pushing to GitHub is allowed without asking.

## Settle with me before building
1. Does the hub live **inside** the V4ULT repo (for example a `hub/` service) or as a **sibling** repo that V4ULT's app talks to?
2. Stack: keep PocketBase/TypeScript, or use a separate service (Python, as the M2 plan assumed, or something else)? Give me trade-offs and a recommendation. The p95 gate and the vault-as-source-of-truth rule both apply either way.
3. Should V4ULT's existing PocketBase tasks and notes be indexed and searchable by the hub too, or kept separate for now?

## How to run the work
You are the **project manager** for this hub. Create and run other chats or sessions as you see fit:
- **Builders** (Builder 1, Builder 2, …): one module or task each, on separate git branches. Two builders never touch the same files.
- **Reviewers** (Reviewer 1, …): a separate session reviews each builder's diff before merge. Use Opus for review and for bugs that keep coming back. Use cheaper models for routine building, so tokens aren't wasted.
- If your environment can't start parallel sessions, run the same tasks one after another.
- Every task ends with its tests green and lint clean. Show me evidence (command output), not claims.

## Order
1. **Start now** (doesn't wait on Kira): note parser, store, hybrid search, indexer and watcher, memory writer.
2. **The API layer and MCP** wait until Kira's M0 contracts are merged. I'll tell you, or check `contracts/` in the Kira repo.
3. Deploy on the laptop, run the latency benchmark from the desktop, and report the p50/p95/p99 numbers to me.

When done, give me a short report for Kira's project manager: the repo, branch or tag, base URL and port, how to get the token, the contract-test result and the benchmark numbers.

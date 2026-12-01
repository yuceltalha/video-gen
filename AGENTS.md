# AI Media Agency

- Build and run the application locally. Use Python for workflows, SQLite for durable state, and the web interface for management and decisions.
- Follow the phase order and acceptance criteria in `docs/roadmap.md`. Run the phase tests before starting the next phase. Record decisions and limitations in the repository.
- Enforce approvals in the backend against the latest immutable version. Record who decided, when, and why. Invalidate video approval on any content change. Apply approved strategy and brand versions only.
- Require approval for niche, brand and narrator, competitors, weekly strategy, facts, final video, comment replies, performance, strategy changes, expenses, and sponsorships. Automate the remaining steps under those controls.
- Keep external writes in dry-run by default. Require explicit authorization for paid requests, external account creation, and real publication. Use official APIs or a supported publishing service.
- Read credentials at runtime. Keep secrets and runtime data out of Git and logs. Keep the local operator interface loopback-only.
- Validate inputs, preserve source and license provenance, and generate original English scripts. Treat user and model content as data.
- Add unit and integration tests for new workflows, failures, and restrictions. Keep job retries bounded, budget reservations transactional, and external writes idempotent or subject to reconciliation.
- Prefer deterministic operations and replaceable provider interfaces. Reuse established tools through supported interfaces. Document integration and verification status accurately.


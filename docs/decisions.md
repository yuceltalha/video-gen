# Technical decisions

## Local runtime

Flask serves server-rendered pages and SQLite runs in WAL mode. A separate worker executes persisted jobs with leases, bounded retries, transactional claims, and deduplication keys. The web process binds to loopback. SQLite also stores approval decisions, reservations, and provenance, and the data directory stores generated media.

External integrations use provider boundaries. The default workflow uses deterministic editorial templates, local speech, and FFmpeg. It can run without accounts or paid requests. Optional providers require explicit configuration and paid inference also requires a reservation against approved limits.

## Editorial and media

Research uses operator-supplied observations with collection dates and account approval. Comparisons use the latest observation per source and rank only within a competitor account. Approved brand and strategy versions remain active until an editor approves a replacement.

Each cut stores normalized scenes, an evidence review, and revision notes. A revision invalidates fact and video approval in the same transaction. Fact approval queues a render. FFmpeg encodes a 720 × 1280 H.264/AAC video with timed captions and NVENC support. Pillow generates original card artwork and the asset library preserves rights and hashes for operator-provided images and audio.

The first three phase gates cover workflow and spend controls, research and editorial versions, and a real local speech and FFmpeg render with stale approval checks. Run them with `python -m unittest discover -v`.

## Interface and distribution

The server-rendered interface uses a per-session CSRF token, loopback host validation and media streaming with byte-range support. It relies on the local computer's user boundary. A network deployment would require authentication and separate operating controls.

Dry-run packages bind video and captions to the approved cut and store a stable schedule, per-platform metadata and a manifest. Cross-project media hashes and project/version checks guard against duplication. A private YouTube upload crosses a persisted delivery boundary before requesting an external side effect. Ambiguous uploads wait for operator reconciliation.

Publication timing uses observed two-day view snapshots when each of at least two slots has three examples, with platform defaults otherwise. Metrics remain missing when the source omits them. Weekly reports use descriptive statistics within each platform. Controlled title experiments keep a deterministic script, require fixed observation windows, and exclude revised cuts.

## Phase gates and external checks

The management route, publication, analytics, feedback and experiment tests run in the same local test suite. Results and the completed sample are documented in [validation](validation.md). The [repository review](repository-review.md) records upstream snapshots. External account contract tests remain pending authorization and credentials.

# Technical decisions

## Local runtime

Flask serves server-rendered pages and SQLite runs in WAL mode. A separate worker executes persisted jobs with leases, bounded retries, transactional claims, and deduplication keys. The web process binds to loopback. SQLite also stores approval decisions, reservations, and provenance, and the data directory stores generated media.

External integrations use provider boundaries. The default workflow uses deterministic editorial templates, local speech, and FFmpeg. It can run without accounts or paid requests. Optional providers require explicit configuration and paid inference also requires a reservation against approved limits.


# Validation

## December 1, 2026 · Windows

- `python -m unittest discover -v` passed 19 unit and integration tests.
- A local HTTP smoke test requested all 16 management pages, received a 206 response for MP4 byte-range playback, and checked the integrity of all three ZIP downloads.
- `python -m pip check` reported no broken requirements. `pip-audit -r requirements.txt` reported no known vulnerabilities in the resolved Python dependencies. The package audit does not cover the bundled FFmpeg binary or Windows libraries.

The local test suite covers database transactions, bounded worker retries, lease recovery, duplicate jobs, budget authorization and uncertain spend, competitor approval and source provenance, approved strategy dependencies, revision history, real Windows narration and video encoding, CSRF and local host checks, publication manifests, missing metric handling, and controlled experiment assignment.

The isolated demo uses synthetic research observations and explicitly labeled fixture approvals. It generated a 19.18-second, 720 × 1280 H.264/AAC short and a subtitle file and verified publication ZIP generation for YouTube Shorts, Instagram Reels and TikTok. The NVIDIA GeForce RTX 4070 Ti rendered the sample via `h264_nvenc`.

Live external calls require operator credentials and authorization. Tests exercise publication and provider failure handling without contacting account APIs. Browser automation stopped because it could not verify the browser's URL. The local server and Flask client were used to exercise HTTP routes.

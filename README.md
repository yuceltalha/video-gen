# AI Media Agency

A local studio for researching short-form content, approving editorial decisions, producing narrated English videos, and preparing platform-specific publication packages. Python runs the workflows, SQLite stores the audit trail, and Flask serves the loopback management interface.

## Install and start

Use Python 3.11 or later. On Windows, install at least one English Windows desktop speech voice. On Linux, install `espeak-ng` and DejaVu fonts with your package manager. The Windows configuration was used for the recorded validation.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m agency web --port 8000
```

In a second terminal in the same directory, start the worker.

```powershell
.\.venv\Scripts\python.exe -m agency worker
```

Open [the local studio](http://127.0.0.1:8000). On Linux, use `.venv/bin/python` in both commands. The default data directory is `data/`. Keep the web process bound to loopback because the local studio uses the computer's user boundary for access.

## Make a short

1. In **Competitors**, propose accounts for review. Import authorized observations from UTF-8 CSV or enter them individually. Leave unavailable metrics blank. In **Research**, generate and approve an audience recommendation.
2. In **Brand identity**, propose and approve editorial rules and an English narrator. Use an installed voice name such as `Microsoft Zira Desktop` on Windows. `en-us` selects an installed US English voice.
3. In **Content strategy**, generate the weekly plan from the approved audience and brand, then approve it. In **Content calendar**, queue the day's short.
4. In **Video & approvals**, review the script's evidence and approve it. This queues rendering. Review the finished video and approve it, reject it, or request a revision. **Revision requests** lets you edit scenes, change narration and captions, import licensed media, and review past cuts. Any edit starts a new fact and video review.
5. In **Publication**, schedule an approved version and download its MP4, SRT, and JSON manifest. Enabled dry-run automation schedules selected platforms after final approval. Record the platform video ID and timestamp once an authorized operator confirms a public release.
6. In **Performance reports**, import snapshots or enable configured official read APIs. Review the weekly report and approve proposed strategy changes separately. **Comment approval** prepares draft replies for an editor to review before an operator uses the approved text.

Run an isolated sample in a new subfolder of `data/demo/`. It uses clearly labeled demonstration decisions, renders an MP4 and SRT, and creates ZIP packages for all three platforms.

```powershell
.\.venv\Scripts\python.exe -m agency demo
```

The demo always uses local generation and sends nothing to external services.

## Configuration

Set environment variables in each terminal that runs the app. Secrets belong in the process environment or an OS credential manager. Environment-file loading is intentionally absent.

```powershell
$env:AGENCY_DATA = 'C:\path\to\agency-data'
$env:AGENCY_TIMEZONE = 'Europe/Istanbul'
$env:AGENCY_ENCODER = 'auto'
$env:AGENCY_PROVIDER = 'local'
```

- Set `AGENCY_ENCODER=cpu` to use libx264 or `AGENCY_ENCODER=nvenc` to require NVIDIA NVENC. `auto` probes NVENC and falls back to libx264. Set `IMAGEIO_FFMPEG_EXE` to use a maintained FFmpeg binary from your system.
- For Ollama, install and run it locally and set `AGENCY_PROVIDER=ollama` and `AGENCY_MODEL` to an installed local model. The adapter uses `127.0.0.1:11434`.
- For Claude, set `AGENCY_PROVIDER=claude`, `AGENCY_MODEL`, `ANTHROPIC_API_KEY`, `AGENCY_CLAUDE_INPUT_USD_PER_MTOK`, and `AGENCY_CLAUDE_OUTPUT_USD_PER_MTOK`. Use current prices for the configured account and model. Approve daily and monthly limits in **Budget** and set `AGENCY_ALLOW_PAID=yes` to authorize paid inference. The worker reserves an estimated maximum and records usage and calculated cost on response. Reconcile uncertain charges in **Budget**. [Claude pricing](https://platform.claude.com/docs/en/about-claude/pricing)
- To enable daily owned-media snapshots in **System settings**, set the relevant short-lived OAuth access token in the worker environment. Use `AGENCY_YOUTUBE_READ_TOKEN` with Data API and Analytics scopes, `AGENCY_INSTAGRAM_READ_TOKEN` and `AGENCY_META_GRAPH_VERSION` for Instagram Login insights, and `AGENCY_TIKTOK_READ_TOKEN` with TikTok Display video access. Missing metrics remain blank. Token issuance and refresh use the platform's OAuth flow outside this app. [YouTube Analytics](https://developers.google.com/youtube/analytics/reference/reports/query) · [Instagram insights](https://developers.facebook.com/docs/instagram-platform/instagram-api-with-instagram-login/insights) · [TikTok Display API](https://developers.tiktok.com/docs/en/display-api-overview)
- An operator can opt in to a scheduled **private** YouTube upload for a particular approved version. Set `AGENCY_ALLOW_YOUTUBE_UPLOAD=yes` and `AGENCY_YOUTUBE_UPLOAD_TOKEN` with the upload scope in both processes, and authorize the exact upload in **Publication**. Ensure the token will still be valid at delivery time. Review audience designation and public release in YouTube Studio. Other platforms use package handoff. [YouTube resumable uploads](https://developers.google.com/youtube/v3/guides/using_resumable_upload_protocol)

## Operating the local studio

**Workflow monitoring** supports pause, resume, cancel, and retry for eligible tasks. Emergency stop prevents new claims and job commits. A remote request already in progress can still succeed. A lost response after an upload starts is marked uncertain and requires reconciliation before a revision or another delivery attempt. Keep `agency.sqlite3` and its related files with the media directory when taking a backup. Stop both processes before making a file-copy backup.

Fact review checks supplied claims against the supplied source excerpts. Editors still determine whether the source is reliable and the excerpt supports the full claim. Reviewers can attach a source and excerpt to a scene and must explain approval of uncertain claims. The baseline uses original, procedural graphics and records uploaded asset source and rights information.

Experiments change the opening title while holding topic, format, and local narration constant. They require snapshots collected two calendar days after publication and display sample sizes before estimating an effect. Brand changes and strategy recommendations require explicit approval.

## Tests and project notes

```powershell
.\.venv\Scripts\python.exe -m unittest discover -v
.\.venv\Scripts\python.exe -m pip check
```

See [validation results](docs/validation.md), the [development roadmap](docs/roadmap.md), [technical decisions](docs/decisions.md), and the [review of all twelve repositories](docs/repository-review.md).

## Remaining work

- Verify production OAuth credentials, permission scopes, metric availability, token refresh, and the private YouTube upload with operator-authorized accounts.
- Add connected public publishing and comment delivery if the appropriate platform and use case are approved. Instagram and TikTok exports are ready for manual handoff. TikTok Direct Post excludes private upload utilities. [TikTok content sharing guidelines](https://developers.tiktok.com/docs/en/content-sharing-guidelines)
- Add additional permitted competitor data feeds and independent primary-source discovery. The MVP uses operator-entered observations, authorized CSVs, and supplied evidence excerpts.
- Gather actual editorial quality, revision, and cost measurements before selecting Claude for recurrent work. Collect reliable experiment data before introducing predictive models.

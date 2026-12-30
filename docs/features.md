# Features

## Local Engine & Dashboard
- **Localhost-Only by Default**: Runs on `127.0.0.1:8000` so downloads and history stay on your own machine.
- **Dark & Light Themes**: Toggle between dark and light mode directly in the dashboard.
- **Mobile-Friendly Layout**: Responsive UI for desktop and mobile viewports.

## Downloading & Queue Management
- **Formats & Quality**: Video (`MP4` / `Best`), Audio (`MP3`), and `Original` format with quality options from `360p` up to `4K`.
- **Real-Time Progress**: Live progress bar, download speed, and ETA.
- **Queue Controls**: Concurrent downloads, pause/resume, cancel, and retry for failed downloads.
- **Duplicate Detection**: Detects if the same URL and format/quality is already active or completed.
- **SQLite History**: Persists download history locally in `~/.unigrab/history.db`.

## Security
- Blocks non-HTTP(S) schemes and private/loopback IP targets (SSRF protection).
- Sanitizes filenames and enforces dedicated download directory bounds (path traversal protection).
- Validates same-origin/CSRF headers on mutating API endpoints.

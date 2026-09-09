# Otter Wiki — Deploy & Seed Notes (tester-env baseline)

## Source

- **Upstream:** https://github.com/redimp/otterwiki
- **Fork:** https://github.com/sma-rl-dev/otter-wiki
- **Baseline branch:** `tester-env-baseline`
- **Baseline commit:** `d19d906d28cd46043514526bee6e82ae930eb02c` (upstream tag v2.24.0)
- **Docker image tag:** `tester-env-otter-wiki:<hash>` (mutates per patch-set; manual invocations default to `:dev` via `IMAGE_TAG`)

## Deploy

From the fork checkout root (`apps/otter-wiki/` when used as a tester-env submodule):

```bash
./tester-env deploy [--run-id <id>] [--port <port>]
```

- Wipes and recreates `.tester-env/app-data` with a fixed `settings.cfg` (`SECRET_KEY='otter-wiki-tester-env-fixed-secret-key'`, `ADMIN_USER_EMAIL`, `AUTO_APPROVAL=True`, `EMAIL_NEEDS_CONFIRMATION=False`, `WRITE_ACCESS`/`ATTACHMENT_ACCESS='REGISTERED'`)
- Builds the editable-source image from the upstream `Dockerfile` via `docker-compose.tester-env.yml` (single `web` service, bind-mounted `/app-data`)
- Starts on `http://localhost:$PORT/` (default `18087`), waits for HTTP 200 on `/-/healthz`
- Creates the deterministic admin via `flask user create` + password hash set
- Host URL: `http://localhost:$PORT`
- Default credentials: `admin@otterwiki.test` / `otterwiki-admin-123`

## Seed

```bash
./tester-env seed
```

- Copies `tester-env-seed/` (Northstar handbook: `home.md`, `teams.md`, `teams/launch-plan.md`, `teams/launch-plan/release-checklist.txt`) into the mounted git repository
- Removes any `manifest.json`, fixes ownership to `www-data`, and commits deterministically as `Tester Admin <admin@otterwiki.test>` at `2025-01-15T10:00:00Z`

## Verify

```bash
./tester-env verify
```

- Checks served home page contains `Northstar Product Handbook`, `Teams/Launch-Plan` renders `Q4 Launch Plan`, the page index lists `Launch-Plan`, and the launch-plan attachments page lists `release-checklist.txt`
- Passed after two independent reset → deploy → seed cycles (prospect-local, 2026-09-07)

## Reset

```bash
./tester-env reset
```

- `docker compose down --remove-orphans` for this CLI's project only, then removes `.tester-env/app-data`
- Never removes the image (content-addressed tags are shared; reclaim with `scripts/rl-env gc --prune-images`)
- Never touches `alevern/chromium-browser` images or running `chromium-ls*` containers

## Stop

```bash
./tester-env stop
```

- Stops containers without removing `.tester-env/app-data` (preserves database + wiki repo)

## Browser Smoke Evidence (2026-09-07, prospect-local)

- **URL:** `http://host.docker.internal:18087/`
- **Login:** `admin@otterwiki.test` logged in with a visible success notice
- **Smoke page:** created and saved `Browser Smoke Evidence`; rendered text plus saved toast visible; Page Index listed `Browser Smoke Evidence` and `Home`
- **Seed views:** Home showed `Northstar Product Handbook` and `Teams`; Page Index expanded `Teams > Launch-Plan`; `Q4 Launch Plan` displayed its Release Readiness table (`Ready`, `In review`, `Planned`); Attachments listed `release-checklist.txt` (167.0 B), dated 2025-01-15, authored by `Tester Admin`, with the seed commit comment

## Port

- Default `18087`, configurable via `--port` flag; `--run-id <id>` isolates container, project, and data-dir names

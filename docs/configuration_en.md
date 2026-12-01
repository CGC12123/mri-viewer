[← Back to README](../README.md) · [简体中文](configuration.md) | English

# Configuration, Authentication & Remote Access

Copy [`config.example.json`](../config.example.json) to `config.json` (gitignored by default) and update paths to match your server.

## Full `config.json` Example

```json
{
  "datasets": [
    {
      "id": "curated",
      "name": "Example dataset",
      "root": "/path/to/data/reference"
    }
  ],
  "inference_sources": [
    {
      "id": "baseline",
      "name": "Baseline Model",
      "root": "/path/to/runs/baseline/inference"
    }
  ],
  "browse_roots": ["/path/to/data", "/path/to/runs"],
  "host": "127.0.0.1",
  "port": 8765,
  "auth": {
    "mode": "none",
    "allow_unauthenticated_remote": false,
    "session_ttl_hours": 168,
    "cookie_secure": false,
    "password_hash": "",
    "users": []
  }
}
```

### Key Fields

- `datasets`: Preset reference datasets. `id` must be unique (`curated` is selected first if present; otherwise falls back to the first available dataset). `root` points to a folder containing `cases.json`.
- `inference_sources`: Preset model inference result directories.
- `browse_roots`: Directory allowlist for API access and the server folder picker. **Scope this strictly to your dataset and inference run directories** rather than exposing an entire home folder.
- **Two-layer merge** (`config.json` + `.run/viewer-state.json`):
  - `config.json` serves as the read-only base; `.run/viewer-state.json` stores only runtime additions, name/root overrides, and hidden IDs.
  - Newly added `inference_sources` in `config.json` appear automatically, while UI edits/deletions persist across restarts without conflicts.
  - Unavailable or missing directories degrade gracefully with an "unavailable" indicator instead of crashing startup.

---

## Authentication & Role-Based Access Control (RBAC)

Three `auth.mode` options are supported (also overridable via `MRI_VIEWER_AUTH_MODE`):

| Mode | Best For | Behavior |
| --- | --- | --- |
| `none` | Localhost / SSH tunneling | Passwordless access; recommended only with `host: "127.0.0.1"` |
| `password` | Single shared passphrase | Password-only login verified against `auth.password_hash` (or `MRI_VIEWER_PASSWORD`) |
| `users` | Multi-user lab / blind review | Per-user accounts in `auth.users` with `admin` / `reviewer` / `viewer` roles |

### 1. Generate a `scrypt` Password Hash

Never store plaintext passwords in `config.json`. Generate a `scrypt` hash with:

```bash
python -m backend.auth hash-password
```

Paste the resulting `scrypt$...` string into `auth.password_hash` or `auth.users[*].password_hash`.

### 2. Multi-User Roles (`mode: "users"`)

```json
"auth": {
  "mode": "users",
  "allow_unauthenticated_remote": false,
  "session_ttl_hours": 168,
  "cookie_secure": false,
  "users": [
    { "username": "admin", "password_hash": "scrypt$...", "role": "admin" },
    { "username": "doctor", "password_hash": "scrypt$...", "role": "reviewer" },
    { "username": "guest", "password_hash": "scrypt$...", "role": "viewer" }
  ]
}
```

- `admin`: Full access (viewing, scoring, dataset/method mutations, and server folder browsing).
- `reviewer`: Viewing and submitting case review scores/notes; admin mutations and folder browsing are disabled.
- `viewer`: Strictly read-only viewing and model comparison.

### 3. Security Guardrails & Sessions

- Successful login sets an `HttpOnly` + `SameSite=Lax` HMAC-SHA256 signed cookie (`mri_viewer_session`). 10 consecutive failed logins from an IP trigger a 300-second cooldown (`HTTP 429`).
- **Remote bind safety guard**: `run.py` refuses to start if `host` is not localhost and `auth.mode == "none"`, unless `allow_unauthenticated_remote: true` (or `MRI_VIEWER_ALLOW_UNAUTH_REMOTE=1`) is explicitly set.

---

## Access Scenarios & Environment Variables

| Scenario | `host` | Recommended `auth.mode` | URL |
| --- | --- | --- | --- |
| Local machine | `127.0.0.1` | `none` | `http://127.0.0.1:8765/` |
| SSH port forwarding | `127.0.0.1` | `none` | `http://127.0.0.1:18765/` |
| Direct LAN access | `0.0.0.0` | `password` / `users` | `http://SERVER_IP:8765/` |

SSH port forwarding (run on your client machine):

```bash
ssh -p SSH_PORT -N -L 18765:127.0.0.1:8765 USER@SERVER_IP
```

Environment variable overrides:

- `MRI_VIEWER_CONFIG`: Custom config JSON path (default `./config.json`).
- `MRI_VIEWER_STATE`: Custom runtime state path (default `./.run/viewer-state.json`).
- `MRI_VIEWER_AUTH_MODE` / `MRI_VIEWER_PASSWORD` / `MRI_VIEWER_SESSION_SECRET` / `MRI_VIEWER_ALLOW_UNAUTH_REMOTE`: Override auth settings without editing files.

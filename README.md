# SecureShare — Secure Document Sharing Artifact

A full-stack educational secure-document-sharing prototype. The browser encrypts files with **AES-256-GCM** and wraps each fresh AES key with the recipient's **RSA-OAEP (SHA-256)** public key. The FastAPI backend stores and returns the encrypted SDSP package only.

## Architecture

```text
Sender browser
  ├─ Generates/uses recipient RSA public key
  ├─ Encrypts file with AES-256-GCM
  ├─ Wraps AES key with RSA-OAEP
  └─ Sends encrypted SDSP JSON over HTTPS + Bearer token
             |
             v
       FastAPI backend
  ├─ Authenticates API token
  ├─ Validates SDSP package structure and size
  └─ Stores encrypted package in SQLite
             |
        Sharing reference
             |
             v
Recipient browser
  ├─ Retrieves encrypted package
  ├─ Uses recipient private key locally
  ├─ Verifies AES-GCM authentication tag
  └─ Releases plaintext only after successful verification
```

## Repository layout

- `index.html` — browser UI, cryptographic operations, backend connection panel.
- `backend/main.py` — FastAPI endpoints and SQLite persistence.
- `backend/requirements.txt` — backend dependencies.
- `render.yaml` — Render deployment blueprint with persistent disk.

## Run backend locally

Python 3.10+ is recommended.

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Set a strong API token before starting the service:

```bash
# Windows PowerShell
$env:SECURESHARE_API_TOKEN="replace-with-a-long-random-secret"
$env:DATABASE_PATH="./data/secureshare.db"
$env:FRONTEND_ORIGINS="http://localhost:5500,http://127.0.0.1:5500,https://esha949711-crypto.github.io"
uvicorn main:app --reload
```

Health check: `http://127.0.0.1:8000/health`  
Interactive API docs: `http://127.0.0.1:8000/docs`

## Deploy backend on Render

1. Push this repository to GitHub (the blueprint is `render.yaml`).
2. In Render, choose **New → Blueprint** and select this repository.
3. Render creates the `secureshare-api` service, generates `SECURESHARE_API_TOKEN`, and provisions a persistent disk for SQLite.
4. After deployment, copy the service URL, e.g. `https://secureshare-api.onrender.com`.
5. Open the GitHub Pages frontend, select **Backend**, paste the backend URL and the generated `SECURESHARE_API_TOKEN` value from Render Environment, then choose **Check connection**.
6. Encrypt a file, upload the encrypted package, and share the generated reference with the recipient. The recipient retrieves it and decrypts locally.

The browser frontend is hosted separately by GitHub Pages. Backend URL and token are entered in the Backend tab; do not commit secrets to this repository or put them in frontend source code.

## API

- `GET /health` — public health check.
- `POST /api/packages` — authenticated upload; JSON body: `{"package": { ...SDSP package... }}`.
- `GET /api/packages/{id}` — retrieval using an unguessable 128-bit sharing reference (capability link).
- `GET /api/packages?limit=20` — authenticated metadata listing.

Uploads and package listing use `Authorization: Bearer YOUR_TOKEN`. Retrieval uses the unguessable sharing reference as a bearer capability, so do not publish it publicly. The service enforces a configurable 25 MB serialized-package limit by default.

## Security notes

- Plaintext and private keys are never sent to the API by this application.
- The API token authorizes access to package storage; it is a shared demo credential, not per-user identity or recipient authorization.
- Anyone who obtains a sharing reference can retrieve that encrypted package. Treat references as secret bearer links and share them only with the intended recipient. Share references through a trusted channel and keep the token private.
- SQLite persistent storage requires a persistent disk. The included Render blueprint provisions one on a paid disk-capable plan.
- This is a classroom prototype, not a production document-management service. A production deployment should add per-user authentication/authorization, rate limiting, audit retention policies, key verification/signatures, malware scanning strategy, backups, and security review.

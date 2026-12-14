# Deployment

MYOrchard ships as one container: the React application is built at image build
time and served by the FastAPI process that also serves the API.

## 1. Local

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cd frontend && npm install && npm run build && cd ..
.venv/bin/python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 3000
```

Open `http://localhost:3000`. Or use `make install-dev && make build && make serve`.

## 2. Docker

```bash
docker build -t myorchard .
docker run --rm -p 8000:8000 -v "$PWD/storage:/app/storage" myorchard
```

The image runs `uvicorn backend.app.main:app` on `$PORT` (default 8000) and
listens on all interfaces.

## 3. Render (the live instance)

Live URL: **https://myorchard.onrender.com**

1. Push this repository to GitHub (public or private with Render access).
2. In Render choose **New → Web Service** and select the repository.
3. Language: **Docker**. Render reads `./Dockerfile` automatically.
4. Health check path: `/api/health`.
5. Instance type: **Free** (or `0.5c-512mb` / Starter for an always-on service).
6. Deploy. Pushes to `main` redeploy automatically.

No secrets are required. Optional environment variables:

| Variable | Default | Purpose |
| --- | --- | --- |
| `PORT` | `8000` | Port the server binds to (Render sets it) |
| `MYORCHARD_STORAGE_DIR` | `/app/storage` | Datasets, SQLite file, reports, model artifacts |
| `MYORCHARD_MAX_UPLOAD_MB` | `100` | Per-file upload limit |
| `MYORCHARD_MAX_ROWS` | `2000000` | Rows per table |

## 4. Free-plan behaviour

- A free web service **sleeps after 15 minutes** with no inbound traffic and
  takes about a minute to wake. Visitors see a loading page meanwhile.
- The filesystem is **ephemeral**. Uploads, cleaning history, model runs and
  reports disappear on restart or redeploy. The demonstration dataset does not:
  press *Explore the demonstration dataset* to reinstall it.
- Each workspace has **750 free instance hours per month**, shared by all free
  services in that workspace.
- The free instance has **512 MB of memory**. Large uploads near the row limit
  can exhaust it; use the Starter instance for heavy files.

`.github/workflows/keep-alive.yml` pings `/api/health` every 10 minutes so the
demo instance stays warm. Scheduled GitHub runs are best-effort and can be a
few minutes late. GitHub disables scheduled workflows after 60 days without
repository activity; re-enable it in the Actions tab.

## 5. Persistence options

| Option | Works on free plan | Notes |
| --- | --- | --- |
| Ephemeral disk (default) | Yes | Data is lost on restart; demo data is re-installable |
| Render persistent disk mounted at `/app/storage` | No (paid only) | $0.25/GB/month; survives restarts |
| External Postgres | Yes | Would need a storage-layer change; not implemented |

## 6. Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| Page loads but charts fail | API not reachable; check `/api/health` and the browser console |
| `413` on upload | File exceeds `MYORCHARD_MAX_UPLOAD_MB` |
| `400` for a JSON file | The file is not an array of objects or equal-length columns |
| First request takes ~60 s | Free instance was asleep; expected |
| Data gone after a deploy | Ephemeral filesystem; re-upload or reinstall the demo |
| Build fails on `npm ci` | `frontend/package-lock.json` is out of sync with `package.json` |

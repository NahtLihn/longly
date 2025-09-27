# Shortly

Shortly is a minimal URL shortener and analytics dashboard built with Flask and Redis. It exposes a REST API for shortening links and retrieving click metrics while providing a simple web UI for everyday use.

## Features
- Create short URLs via REST API or the provided UI.
- Deduplicate URLs by SHA-256 hash to reuse existing codes.
- Track total clicks, daily clicks, unique visitors (via HyperLogLog), and top referrers.
- Compatible with Redis and Amazon ElastiCache (TLS/AUTH).

## Requirements
- Python 3.10+
- Redis 7+

## Getting Started

```bash
pip install -r requirements.txt
# Start Redis locally
docker run -p 6379:6379 redis:7
# Copy environment template and adjust as needed
cp .env.example .env
# Run the application
python app.py
```

The server listens on `0.0.0.0:$PORT` (default `5000`).

### Environment Variables
The application reads its configuration from the environment (loaded via `.env` when present):

- `REDIS_HOST` – Redis host (default `127.0.0.1`).
- `REDIS_PORT` – Redis port (default `6379`).
- `REDIS_PASSWORD` – Redis AUTH token (leave empty if none).
- `REDIS_USE_TLS` – Set to `true` to enable TLS (for ElastiCache).
- `BASE_URL` – Public base URL used in generated links (e.g. `yourdomain.com`).
- `FLASK_DEBUG` – Enable Flask debug mode when `true`.
- `PORT` – Port for the Flask development server.

### Amazon ElastiCache
To connect to ElastiCache with in-transit encryption:

```bash
export REDIS_HOST=<primary-endpoint>
export REDIS_PORT=6380
export REDIS_PASSWORD=<auth-token>
export REDIS_USE_TLS=true
```

### API Quick Test
Shorten a link:

```bash
curl -X POST http://localhost:5000/api/shorten \
  -H 'Content-Type: application/json' \
  -d '{"longUrl": "https://example.com"}'
```

Fetch stats for a code:

```bash
curl http://localhost:5000/api/stats/<code>
```

Visit `http://localhost:5000/` in your browser to use the UI.

## Project Structure
```
shortly/
├─ app.py
├─ requirements.txt
├─ templates/
│  └─ index.html
├─ static/
│  └─ style.css
├─ .env.example
├─ .gitignore
└─ README.md
```

## License
This project is released under the MIT License.

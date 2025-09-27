import hashlib
import os
from datetime import datetime, timedelta, timezone
from urllib.parse import urlparse

from dotenv import load_dotenv
from flask import Flask, jsonify, redirect, render_template, request
import redis

load_dotenv()

app = Flask(__name__)

# Environment configuration
REDIS_HOST = os.getenv("REDIS_HOST", "127.0.0.1")
REDIS_PORT = int(os.getenv("REDIS_PORT", "6379"))
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD") or None
REDIS_USE_TLS = os.getenv("REDIS_USE_TLS", "false").lower() == "true"
BASE_URL = os.getenv("BASE_URL", "localhost:5000")

redis_client = redis.Redis(
    host=REDIS_HOST,
    port=REDIS_PORT,
    password=REDIS_PASSWORD,
    ssl=REDIS_USE_TLS,
    decode_responses=True,
)


def client_ip() -> str:
    """Return the visitor IP using X-Forwarded-For when available."""
    forwarded_for = request.headers.get("X-Forwarded-For")
    if forwarded_for:
        return forwarded_for.split(",")[0].strip()
    return request.remote_addr or "unknown"


def referer_host() -> str:
    """Extract the host component of the Referer header."""
    referer = request.headers.get("Referer")
    if not referer:
        return "direct"
    parsed = urlparse(referer)
    return parsed.netloc or "direct"


def today_key() -> str:
    """Return today's date formatted as YYYYMMDD in UTC."""
    return datetime.utcnow().strftime("%Y%m%d")


def iso_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def validate_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
    except ValueError:
        return False
    if parsed.scheme not in {"http", "https"}:
        return False
    if not parsed.netloc:
        return False
    return True


@app.route("/")
def index():
    return render_template("index.html", base_url=BASE_URL)


@app.route("/api/shorten", methods=["POST"])
def api_shorten():
    data = request.get_json(silent=True) or {}
    long_url = data.get("longUrl")

    if not long_url:
        return jsonify({"ok": False, "error": "longUrl is required"}), 400
    if not validate_url(long_url):
        return jsonify({"ok": False, "error": "Invalid URL. Use http or https."}), 400

    url_hash = hashlib.sha256(long_url.encode("utf-8")).hexdigest()
    map_key = f"map:sha:{url_hash}"
    existing_code = redis_client.get(map_key)

    if existing_code:
        short_url = f"http://{BASE_URL}/{existing_code}"
        return jsonify({"ok": True, "code": existing_code, "short": short_url})

    # Generate short code from hash, regenerate on collisions by using more characters
    code = url_hash[:7]
    idx = 7
    while redis_client.exists(f"url:{code}"):
        idx += 1
        code = url_hash[:idx]
        if idx >= len(url_hash):
            # fallback: append timestamp hash if ever exhausted (extremely unlikely)
            extra_hash = hashlib.sha256((long_url + iso_now()).encode("utf-8")).hexdigest()
            code = extra_hash[:7]
            idx = 7

    created_at = iso_now()
    redis_client.hset(f"url:{code}", mapping={"long": long_url, "createdAt": created_at})
    redis_client.set(map_key, code)

    short_url = f"http://{BASE_URL}/{code}"
    return jsonify({"ok": True, "code": code, "short": short_url})


@app.route("/<code>")
def redirect_code(code: str):
    url_data = redis_client.hgetall(f"url:{code}")
    long_url = url_data.get("long") if url_data else None
    if not long_url:
        return render_template("index.html", base_url=BASE_URL, error="Short code not found."), 404

    pipe = redis_client.pipeline()
    pipe.incr(f"stats:clicks:{code}")
    pipe.incr(f"stats:day:{code}:{today_key()}")
    pipe.pfadd(f"stats:uv:{code}", client_ip())
    pipe.zincrby(f"stats:ref:{code}", 1, referer_host())
    pipe.execute()

    return redirect(long_url, code=302)


@app.route("/api/stats/<code>")
def api_stats(code: str):
    url_data = redis_client.hgetall(f"url:{code}")
    if not url_data:
        return jsonify({"ok": False, "error": "Short code not found"}), 404

    total_clicks = int(redis_client.get(f"stats:clicks:{code}") or 0)
    unique_visitors = int(redis_client.pfcount(f"stats:uv:{code}"))

    # Gather last 7 days data including today
    days = []
    pipeline = redis_client.pipeline()
    today = datetime.utcnow().date()
    for offset in range(7):
        day = today - timedelta(days=offset)
        days.append(day)
        pipeline.get(f"stats:day:{code}:{day.strftime('%Y%m%d')}")
    day_counts = pipeline.execute()

    last7_days = []
    for day, count in zip(days, day_counts):
        last7_days.append({
            "date": day.strftime("%Y-%m-%d"),
            "clicks": int(count or 0),
        })
    last7_days.sort(key=lambda item: item["date"])  # chronological order

    top_referrers_raw = redis_client.zrevrange(f"stats:ref:{code}", 0, 9, withscores=True)
    top_referrers = [
        {"host": host, "clicks": int(score)} for host, score in top_referrers_raw
    ]

    response = {
        "ok": True,
        "code": code,
        "longUrl": url_data.get("long"),
        "createdAt": url_data.get("createdAt"),
        "totalClicks": total_clicks,
        "uniqueVisitors": unique_visitors,
        "last7Days": last7_days,
        "topReferrers": top_referrers,
    }
    return jsonify(response)


@app.errorhandler(404)
def handle_404(error):
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": "Not found"}), 404
    return error


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    debug = os.getenv("FLASK_DEBUG", "false").lower() == "true"
    app.run(host="0.0.0.0", port=port, debug=debug)

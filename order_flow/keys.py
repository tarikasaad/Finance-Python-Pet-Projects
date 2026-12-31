"""Alpaca market data keys, from the environment or the .env file in this folder. Never printed."""
import os
from pathlib import Path
ENV = Path(__file__).resolve().parent / ".env"

def headers() -> dict:
    v = {}
    if ENV.exists():
        for l in ENV.read_text(encoding="utf-8").splitlines():
            if "=" in l and not l.lstrip().startswith("#"):
                k, x = l.split("=", 1); v[k.strip()] = x.strip().strip("\"'")
    get = lambda k: os.environ.get(k) or v.get(k)
    a, b = get("ALPACA_API_KEY"), get("ALPACA_SECRET_KEY")
    if not a or not b: raise SystemExit("Alpaca keys missing: copy .env.example to .env and fill ALPACA_API_KEY and ALPACA_SECRET_KEY (a free account is enough)")
    return {"APCA-API-KEY-ID": a, "APCA-API-SECRET-KEY": b}

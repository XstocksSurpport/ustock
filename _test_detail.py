import json
import httpx
from pathlib import Path

key = ""
for line in Path(".env").read_text(encoding="utf-8").splitlines():
    if line.startswith("FMP_API_KEY="):
        key = line.split("=", 1)[1].strip().strip('"')

r = httpx.get(
    "https://financialmodelingprep.com/stable/profile",
    params={"symbol": "AAPL", "apikey": key},
    timeout=15,
)
if r.status_code == 200 and r.json():
    print(list(r.json()[0].keys()))

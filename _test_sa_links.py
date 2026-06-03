import re
import httpx

r = httpx.get(
    "https://stockanalysis.com/stocks/aapl/company/",
    headers={"User-Agent": "Mozilla/5.0"},
    timeout=20,
)
WEBSITE_RE = re.compile(r'Website</span>[\s\S]{0,300}?href="(https?://[^"]+)"', re.I)
for pat in [WEBSITE_RE, re.compile(r'href="(https?://(?:www\.)?(?:twitter|x)\.com/[^"]+)"', re.I)]:
    m = pat.search(r.text)
    print(m.group(1) if m else "none")

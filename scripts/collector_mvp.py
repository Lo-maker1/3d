import asyncio
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
import httpx

SOURCES = {
    "matchendirect": "https://www.matchendirect.fr/live-foot/",
    "fbref": "https://fbref.com/en/",
}

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
}


async def fetch_source(client: httpx.AsyncClient, name: str, url: str) -> dict:
    out_dir = Path("snapshots") / datetime.now(timezone.utc).strftime("%Y-%m-%d")
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        resp = await client.get(url, headers=HEADERS, timeout=20.0)
        raw = resp.content
        digest = hashlib.sha256(raw).hexdigest()[:12]
        file_path = out_dir / f"{name}_{digest}.html"
        file_path.write_bytes(raw)
        return {
            "source": name,
            "status": resp.status_code,
            "bytes": len(raw),
            "saved_to": str(file_path),
        }
    except Exception as exc:
        return {"source": name, "status": "error", "error": str(exc)}


async def main() -> None:
    async with httpx.AsyncClient(follow_redirects=True) as client:
        tasks = [fetch_source(client, k, v) for k, v in SOURCES.items()]
        results = await asyncio.gather(*tasks)
    print(json.dumps(results, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    asyncio.run(main())

import json
import re
from pathlib import Path
from bs4 import BeautifulSoup


def find_latest_matchendirect_html() -> Path | None:
    files = sorted(Path("snapshots").rglob("matchendirect_*.html"))
    return files[-1] if files else None


def parse_matchendirect(html_path: Path) -> list[dict]:
    html = html_path.read_text(encoding="utf-8", errors="ignore")
    soup = BeautifulSoup(html, "lxml") if "lxml" in html else BeautifulSoup(html, "html.parser")

    matches: list[dict] = []
    # Recherche générique des lignes / blocs de rencontre pour inspecter la structure réelle
    for row in soup.select("tr, [class*='match'], [class*='rencontre']"):
        text = re.sub(r"\s+", " ", row.get_text(" ", strip=True))
        if len(text) < 8 or len(text) > 220:
            continue
        if re.search(r"\b\d{1,2}[:h]\d{2}\b|\b\d+\s*-\s*\d+\b", text):
            matches.append({"raw": text})

    # Déduplication simple en conservant l'ordre
    seen: set[str] = set()
    unique: list[dict] = []
    for m in matches:
        if m["raw"] not in seen:
            seen.add(m["raw"])
            unique.append(m)
    return unique[:40]


def main() -> None:
    path = find_latest_matchendirect_html()
    if not path:
        print(json.dumps({"error": "Aucun snapshot matchendirect trouvé"}, ensure_ascii=False))
        return
    data = parse_matchendirect(path)
    out = Path("parsed_matches.json")
    out.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"source_file": str(path), "count": len(data), "sample": data[:5]}, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

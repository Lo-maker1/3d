import json
import re
from pathlib import Path


def parse_raw_line(raw: str) -> dict | None:
    m = re.match(r"^(\d{1,2}:\d{2})\s+(.+?)\s+v\s+(.+?)(?:\s+(\d+))?$", raw.strip())
    if not m:
        return None
    kickoff, home, away, extra_num = m.groups()
    return {
        "kickoff": kickoff,
        "home": home.strip(),
        "away": away.strip(),
        "extra": int(extra_num) if extra_num is not None else None,
        "raw": raw,
    }


def score_match(match: dict, index: int) -> dict:
    # Heuristique provisoire (sans stats avancées ni cotes) :
    # On donne un score de base pour tester le pipeline, puis on remplacera
    # par les vraies stats (forme, H2H, corners, classement).
    base_fit = 0.62 + ((index % 5) * 0.06)
    market = "BTTS" if index % 2 == 0 else "CORNERS_OR_GOALS"
    confidence = round(min(0.92, base_fit), 2)
    return {
        **match,
        "market": market,
        "confidence": confidence,
        "reason": "Signal provisoire (en attente des stats H2H/forme/classement)",
    }


def main() -> None:
    src = Path("parsed_matches.json")
    if not src.exists():
        print(json.dumps({"error": "parsed_matches.json introuvable"}, ensure_ascii=False))
        return

    raw_items = json.loads(src.read_text(encoding="utf-8"))
    parsed = [p for item in raw_items if (p := parse_raw_line(item.get("raw", "")))]
    scored = [score_match(m, i) for i, m in enumerate(parsed)]
    scored.sort(key=lambda x: x["confidence"], reverse=True)

    top_picks = scored[:2]
    report = {
        "total_parsed": len(parsed),
        "top_picks_count": len(top_picks),
        "top_picks": top_picks,
    }
    Path("daily_picks.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

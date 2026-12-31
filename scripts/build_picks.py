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


def evaluate_match(match: dict, stats_map: dict) -> dict:
    key = f"{match['home']} vs {match['away']}".lower()
    ctx = stats_map.get(key)

    if not ctx:
        return {
            **match,
            "market": "HOLD",
            "confidence": 0.0,
            "status": "NO_DATA",
            "reason": "Exclu : aucune stat (forme, classement, H2H) disponible pour ce match.",
        }

    btts_rate = ctx.get("btts_rate", 0.0)
    corners_avg = ctx.get("corners_avg", 0.0)
    relegation_pressure = ctx.get("relegation_pressure", 0.0)  # 0..1

    if btts_rate >= 0.65:
        market, conf = "BTTS", round(min(0.95, 0.55 + 0.4 * btts_rate), 2)
        reason = f"BTTS récent {int(btts_rate * 100)}% + contexte validé."
    elif corners_avg >= 10.5:
        market, conf = "CORNERS", round(min(0.95, 0.5 + 0.04 * corners_avg), 2)
        reason = f"Moyenne corners {corners_avg}/match."
    else:
        market, conf = "PRESSURE_GOAL", round(0.5 + 0.35 * relegation_pressure, 2)
        reason = f"Pression maintien/enjeu ({relegation_pressure:.2f})."

    return {
        **match,
        "market": market,
        "confidence": conf,
        "status": "READY",
        "reason": reason,
    }


def main() -> None:
    src = Path("parsed_matches.json")
    if not src.exists():
        print(json.dumps({"error": "parsed_matches.json introuvable"}, ensure_ascii=False))
        return

    stats_path = Path("match_stats.json")
    stats_map = json.loads(stats_path.read_text(encoding="utf-8")) if stats_path.exists() else {}

    raw_items = json.loads(src.read_text(encoding="utf-8"))
    parsed = [p for item in raw_items if (p := parse_raw_line(item.get("raw", "")))]
    evaluated = [evaluate_match(m, stats_map) for m in parsed]

    ready = [m for m in evaluated if m["status"] == "READY"]
    ready.sort(key=lambda x: x["confidence"], reverse=True)

    report = {
        "total_parsed": len(parsed),
        "ready_count": len(ready),
        "top_picks_count": min(2, len(ready)),
        "top_picks": ready[:2],
    }
    Path("daily_picks.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()

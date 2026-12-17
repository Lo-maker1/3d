import argparse
import json
from pathlib import Path
from predictor_engine import charger_rounds_json, predire_global


def main():
    parser = argparse.ArgumentParser(description="Analyse Oddelyx Marché en ligne de commande")
    parser.add_argument("fichier_json", help="Chemin vers oddelyx_rounds_*.json")
    parser.add_argument("--seuil", type=float, default=0.58, help="Seuil de confiance (ex: 0.58)")
    parser.add_argument("--dedup", type=float, default=5.0, help="Fenêtre anti-doublon en secondes")
    parser.add_argument("--export-json", type=str, default="", help="Sauvegarder le résultat dans un fichier JSON")
    args = parser.parse_args()

    path = Path(args.fichier_json)
    if not path.exists():
        raise FileNotFoundError(f"Fichier introuvable : {path}")

    with path.open("r", encoding="utf-8") as f:
        records = json.load(f)

    df, players_df = charger_rounds_json(records, dedup_seconds=args.dedup)
    res = predire_global(df, players_df, seuil=args.seuil)

    summary = {
        "source_file": str(path),
        "rounds_analyzed": int(len(df)),
        "players_rows": int(len(players_df)),
        "decision": res["decision"],
        "confidence_pct": res["confiance_pct"],
        "hausse_pct": res["hausse_pct"],
        "baisse_pct": res["baisse_pct"],
        "recurrence": res["rec"],
        "public_affluence": res["pub"],
        "multiplicateurs": res["mult"],
        "joueurs_score": res["jou"]["score"],
    }

    print("=== ODDELYX MARCHÉ — ANALYSE CLI ===")
    print(f"Manches analysées   : {summary['rounds_analyzed']}")
    print(f"Signal              : {summary['decision']} ({summary['confidence_pct']} %)")
    print(f"Hausse / Baisse     : {summary['hausse_pct']} % / {summary['baisse_pct']} %")
    print(f"Récurrence          : {summary['recurrence']}")
    print(f"Public & Affluence  : {summary['public_affluence']}")
    print(f"Multiplicateurs     : {summary['multiplicateurs']}")
    print(f"Score Joueurs       : {summary['joueurs_score']}")

    if args.export_json:
        out_path = Path(args.export_json)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with out_path.open("w", encoding="utf-8") as out:
            json.dump(summary, out, indent=2, ensure_ascii=False)
        print(f"Export enregistré   : {out_path}")


if __name__ == "__main__":
    main()

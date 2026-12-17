import re
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier


def _parse_best_player(raw_str: str) -> dict:
    if not raw_str:
        return {"best_name": "", "best_gain": np.nan, "best_stake": np.nan}
    cleaned = raw_str.replace("\u202f", "").replace("\xa0", "").replace(",", ".")
    parts = [p.strip() for p in cleaned.split("/") if p.strip()]
    best_name = parts[2] if len(parts) >= 3 else ""

    gain_m = re.search(r"(\d+(?:\.\d+)?)\s*\$US", cleaned)
    stake_m = re.search(r"Mise\s+(\d+(?:\.\d+)?)", cleaned, re.IGNORECASE)

    return {
        "best_name": best_name,
        "best_gain": float(gain_m.group(1)) if gain_m else np.nan,
        "best_stake": float(stake_m.group(1)) if stake_m else np.nan,
    }


def charger_rounds_json(records: list[dict], dedup_seconds: float = 5.0) -> tuple[pd.DataFrame, pd.DataFrame]:
    rows = []
    player_rows = []

    for rec in records:
        ended_at = pd.to_datetime(rec.get("ended_at"), errors="coerce")
        peak_multi = pd.to_numeric(rec.get("peak_multi"), errors="coerce")
        hausse_pct = pd.to_numeric(rec.get("hausse_pct"), errors="coerce")
        baisse_pct = pd.to_numeric(rec.get("baisse_pct"), errors="coerce")
        nb_joueurs = pd.to_numeric(rec.get("nb_joueurs"), errors="coerce")
        moyenne_tours = pd.to_numeric(rec.get("moyenne_tours"), errors="coerce")
        hist_dir = str(rec.get("last_history_dir", "")).upper().strip()
        best_info = _parse_best_player(str(rec.get("best_player", "")))

        rows.append({
            "round_id": rec.get("round_id"),
            "ended_at": ended_at,
            "reason": rec.get("reason", ""),
            "peak_multi": float(peak_multi) if pd.notna(peak_multi) else np.nan,
            "hausse_pct": float(hausse_pct) if pd.notna(hausse_pct) else np.nan,
            "baisse_pct": float(baisse_pct) if pd.notna(baisse_pct) else np.nan,
            "nb_joueurs": float(nb_joueurs) if pd.notna(nb_joueurs) else np.nan,
            "moyenne_tours": float(moyenne_tours) if pd.notna(moyenne_tours) else np.nan,
            "hist_dir": hist_dir,
            **best_info,
        })

        for p in rec.get("players", []) or []:
            j = str(p.get("joueur", "")).strip()
            mise = pd.to_numeric(p.get("mise"), errors="coerce")
            multi = pd.to_numeric(p.get("multi"), errors="coerce")
            if j and pd.notna(mise) and pd.notna(multi):
                player_rows.append({
                    "ended_at": ended_at,
                    "joueur": j,
                    "mise": float(mise),
                    "multi": float(multi),
                    "gain_estime": round(float(mise) * float(multi), 2),
                })

    df = pd.DataFrame(rows).sort_values("ended_at").reset_index(drop=True)

    if not df.empty and len(df) > 1:
        keep_mask = [True]
        for i in range(1, len(df)):
            dt_diff = (df.loc[i, "ended_at"] - df.loc[i - 1, "ended_at"]).total_seconds()
            same_peak = abs(df.loc[i, "peak_multi"] - df.loc[i - 1, "peak_multi"]) < 1e-6
            if pd.notna(dt_diff) and dt_diff <= dedup_seconds and same_peak:
                keep_mask.append(False)
            else:
                keep_mask.append(True)
        df = df[keep_mask].reset_index(drop=True)

    if not df.empty:
        df["move_up"] = (df["peak_multi"].diff() > 0).astype(float)
        df.loc[df["peak_multi"].diff().isna(), "move_up"] = np.nan
        df["delta_hausse_pct"] = df["hausse_pct"].diff()
        df["delta_joueurs_pct"] = df["nb_joueurs"].pct_change()
        df["ratio_vs_moy"] = df["peak_multi"] / df["moyenne_tours"].replace(0, np.nan)

    players_df = pd.DataFrame(player_rows)
    return df, players_df


def score_recurrence(df: pd.DataFrame) -> dict:
    moves = df["move_up"].dropna().astype(int).tolist()
    if len(moves) < 4:
        return {"up_rate": 50.0, "streak": 0, "cond_up": 50.0, "score": 0.0, "n": len(moves)}

    up_rate = float(np.mean(moves) * 100.0)
    last_val = moves[-1]
    streak = 0
    for v in reversed(moves):
        if v == last_val:
            streak += 1
        else:
            break
    signed_streak = streak if last_val == 1 else -streak

    k = abs(signed_streak)
    target = 1 if signed_streak > 0 else 0
    matched_next = []
    for i in range(k, len(moves) - 1):
        if all(moves[j] == target for j in range(i - k, i)):
            matched_next.append(moves[i])

    cond_up = float(np.mean(matched_next) * 100.0) if len(matched_next) >= 2 else up_rate
    score = float(np.clip((cond_up - 50.0) / 25.0, -1.0, 1.0))

    return {
        "up_rate": round(up_rate, 1),
        "streak": signed_streak,
        "cond_up": round(cond_up, 1),
        "score": round(score, 3),
        "n": len(moves),
    }


def score_public_et_affluence(df: pd.DataFrame) -> dict:
    if df.empty:
        return {"hausse_pct": 50.0, "delta_hausse": 0.0, "delta_joueurs_pct": 0.0, "score": 0.0}

    last = df.iloc[-1]
    h = float(last["hausse_pct"]) if pd.notna(last["hausse_pct"]) else 50.0
    dh = float(last["delta_hausse_pct"]) if pd.notna(last.get("delta_hausse_pct")) else 0.0
    dj = float(last["delta_joueurs_pct"]) if pd.notna(last.get("delta_joueurs_pct")) else 0.0

    imbalance = (h - 50.0) / 50.0
    momentum_h = np.clip(dh / 20.0, -0.5, 0.5)
    crowd_boost = np.clip(dj * 0.5, -0.25, 0.25)

    score = float(np.clip(0.6 * imbalance + 0.25 * momentum_h + 0.15 * crowd_boost, -1.0, 1.0))
    return {
        "hausse_pct": round(h, 1),
        "delta_hausse": round(dh, 1),
        "delta_joueurs_pct": round(dj * 100.0, 1),
        "score": round(score, 3),
    }


def score_multiplicateurs(df: pd.DataFrame) -> dict:
    valid = df.dropna(subset=["peak_multi"]).copy()
    if len(valid) < 3:
        return {"last_peak": np.nan, "avg_peak": np.nan, "ratio_vs_moy": np.nan, "score": 0.0}

    last_peak = float(valid["peak_multi"].iloc[-1])
    avg_peak = float(valid["peak_multi"].tail(8).mean())
    ratio_moy = float(valid["ratio_vs_moy"].dropna().iloc[-1]) if valid["ratio_vs_moy"].notna().any() else 1.0

    diff_rel = (avg_peak - last_peak) / max(avg_peak, 1.0)
    score = float(np.clip(diff_rel * 0.8, -1.0, 1.0))

    return {
        "last_peak": round(last_peak, 2),
        "avg_peak": round(avg_peak, 2),
        "ratio_vs_moy": round(ratio_moy, 2),
        "score": round(score, 3),
    }


def score_joueurs(df: pd.DataFrame, players_df: pd.DataFrame, top_n: int = 8) -> dict:
    if players_df.empty:
        return {"table": pd.DataFrame(), "top_best_winners": pd.DataFrame(), "score": 0.0}

    stats = (
        players_df.groupby("joueur", as_index=False)
        .agg(
            apparitions=("multi", "count"),
            mise_moy=("mise", "mean"),
            multi_moy=("multi", "mean"),
            gain_est_total=("gain_estime", "sum"),
        )
        .sort_values(by=["apparitions", "gain_est_total", "multi_moy"], ascending=[False, False, False])
    )
    top = stats.head(top_n).copy()
    for col in ["mise_moy", "multi_moy", "gain_est_total"]:
        top[col] = top[col].round(2)

    best_df = df.dropna(subset=["best_name"])
    best_winners = pd.DataFrame()
    if not best_df.empty and (best_df["best_name"] != "").any():
        bw = best_df[best_df["best_name"] != ""].groupby("best_name", as_index=False).agg(
            titres=("best_name", "count"),
            gain_moy=("best_gain", "mean"),
            mise_moy=("best_stake", "mean"),
        )
        best_winners = bw.sort_values(by=["titres", "gain_moy"], ascending=[False, False]).head(5).round(2)

    avg_m = float(top["multi_moy"].mean()) if not top.empty else 2.0
    score = float(np.clip((avg_m - 2.0) * 1.2, -1.0, 1.0))

    return {"table": top, "top_best_winners": best_winners, "score": round(score, 3)}


def predire_global(df: pd.DataFrame, players_df: pd.DataFrame, seuil: float = 0.58) -> dict:
    rec = score_recurrence(df)
    pub = score_public_et_affluence(df)
    mult = score_multiplicateurs(df)
    jou = score_joueurs(df, players_df)

    ml_prob = 0.5
    ml_df = df.dropna(subset=["peak_multi", "move_up"]).copy()
    ml_df["hausse_pct"] = ml_df["hausse_pct"].fillna(50.0)
    ml_df["nb_joueurs"] = ml_df["nb_joueurs"].fillna(
        ml_df["nb_joueurs"].median() if ml_df["nb_joueurs"].notna().any() else 1500.0
    )
    ml_df["lag_peak"] = ml_df["peak_multi"].shift(1)
    clean = ml_df.dropna(subset=["lag_peak"])

    if len(clean) >= 8 and clean["move_up"].nunique() > 1:
        feats = ["peak_multi", "lag_peak", "hausse_pct", "nb_joueurs"]
        X = clean[feats].iloc[:-1]
        y = clean["move_up"].astype(int).iloc[:-1]
        clf = GradientBoostingClassifier(n_estimators=60, max_depth=2, random_state=42)
        clf.fit(X, y)
        ml_prob = float(clf.predict_proba(clean[feats].iloc[[-1]])[0][1])

    p_rec = 0.5 + 0.25 * rec["score"]
    p_pub = 0.5 + 0.25 * pub["score"]
    p_mult = 0.5 + 0.20 * mult["score"]
    p_jou = 0.5 + 0.20 * jou["score"]

    final_up = float(
        np.clip(0.30 * ml_prob + 0.30 * p_rec + 0.20 * p_pub + 0.10 * p_mult + 0.10 * p_jou, 0.01, 0.99)
    )
    final_down = 1.0 - final_up

    if final_up >= seuil:
        decision = "HAUSSE"
        conf = final_up
    elif final_down >= seuil:
        decision = "BAISSE"
        conf = final_down
    else:
        decision = "NEUTRE"
        conf = max(final_up, final_down)

    return {
        "decision": decision,
        "confiance_pct": round(conf * 100, 1),
        "hausse_pct": round(final_up * 100, 1),
        "baisse_pct": round(final_down * 100, 1),
        "rec": rec,
        "pub": pub,
        "mult": mult,
        "jou": jou,
    }

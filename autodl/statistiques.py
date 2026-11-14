"""Statistiques sur la durée : envoyé et ratio par mois (relevés), ajouts par mois et par type, rentabilité de
chaque catégorie depuis son ajout, top des torrents qui ont le plus envoyé. Lecture seule.
"""
from __future__ import annotations

import collections
import time

from .commun import _human
from .contenu import guess_type

MOIS = ("janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc.")


def month_label(key: str) -> str:
    year, month = key.split("-")
    return f"{MOIS[int(month) - 1]} {year}"


def by_month(releves: list[dict]) -> list[dict]:
    """Envoyé et reçu de chaque mois (écart entre le premier et le dernier relevé du mois, plus la journée
    qui le relie au mois précédent), ratio en fin de mois."""
    months: dict[str, dict] = {}
    prev = None
    for r in sorted(releves, key=lambda r: r["jour"]):
        key = r["jour"][:7]
        m = months.setdefault(key, {"mois": key, "libelle": month_label(key), "envoye": 0, "recu": 0, "jours": 0})
        if prev is not None:
            m["envoye"] += max(r["envoye"] - prev["envoye"], 0)
            m["recu"] += max(r["recu"] - prev["recu"], 0)
        m["ratio"] = r["ratio"]
        m["jours"] += 1
        prev = r
    out = list(months.values())
    for m in out:
        m["envoye_txt"], m["recu_txt"] = _human(m["envoye"]), _human(m["recu"])
    return out


def compute(releves: list[dict], state, torrents: list[dict], own_tag: str, now: float | None = None) -> dict:
    now = now or time.time()
    own = {t["hash"].lower(): t for t in torrents if own_tag in [x.strip() for x in t.get("tags", "").split(",")]}

    adds = collections.defaultdict(collections.Counter)  # mois -> type -> nombre
    first_added: dict[str, str] = {}
    for h, entry in state.seen.items():
        when = entry.get("added", "")
        if len(when) < 7:
            continue
        kind = entry.get("type") or guess_type(entry.get("title", ""))
        adds[when[:7]][kind] += 1
        if kind not in first_added or when < first_added[kind]:
            first_added[kind] = when[:10]

    cats: dict[str, dict] = {}
    for h, t in own.items():
        kind = state.seen.get(h, {}).get("type") or guess_type(t.get("name", ""))
        c = cats.setdefault(kind, {"type": kind, "torrents": 0, "taille": 0, "envoye": 0, "sans_envoi": 0})
        c["torrents"] += 1
        c["taille"] += int(t.get("size", 0))
        c["envoye"] += int(t.get("uploaded", 0))
        c["sans_envoi"] += not t.get("uploaded")
    categories = []
    for c in cats.values():
        c.update(rendement=round(c["envoye"] / c["taille"], 2) if c["taille"] else 0.0,
                 moyenne_txt=_human(c["envoye"] // max(c["torrents"], 1)), taille_txt=_human(c["taille"]),
                 envoye_txt=_human(c["envoye"]), depuis=first_added.get(c["type"], ""))
        categories.append(c)
    categories.sort(key=lambda c: -c["rendement"])

    top = sorted(own.values(), key=lambda t: -int(t.get("uploaded", 0)))[:20]
    top_rows = [{"nom": t.get("name", "?"), "hash": t["hash"].lower(),
                 "type": state.seen.get(t["hash"].lower(), {}).get("type") or guess_type(t.get("name", "")),
                 "envoye": int(t.get("uploaded", 0)), "envoye_txt": _human(int(t.get("uploaded", 0))),
                 "taille_txt": _human(int(t.get("size", 0))),
                 "rendement": round(int(t.get("uploaded", 0)) / int(t["size"]), 1) if t.get("size") else 0,
                 "jours": max(int((now - (t.get("added_on") or now)) // 86400), 0)} for t in top]

    total_up = sum(int(t.get("uploaded", 0)) for t in own.values())
    return {
        "genere_le": now,
        "totaux": {"ajoutes": len(state.seen), "presents": len(own), "envoye": total_up, "envoye_txt": _human(total_up),
                   "taille_txt": _human(sum(int(t.get("size", 0)) for t in own.values())),
                   "rendement": round(total_up / max(sum(int(t.get("size", 0)) for t in own.values()), 1), 2)},
        "mois": by_month(releves),
        "ajouts_par_mois": [{"mois": k, "libelle": month_label(k), "types": dict(v), "total": sum(v.values())}
                            for k, v in sorted(adds.items())],
        "categories": categories,
        "top": top_rows,
    }

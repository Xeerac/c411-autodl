"""Simulateur de filtres : sur les derniers torrents de c411, combien seraient acceptés, et pourquoi les
autres seraient refusés, catégorie par catégorie. Ne télécharge rien et n'ajoute rien.

Applique exactement les mêmes règles que le passage normal : réglages par catégorie, favoris, filtres,
torrents déjà présents. Le ratio, le budget du jour et l'espace disque ne sont pas simulés (ils dépendent
du moment) : le résultat dit ce que les filtres laissent passer.
"""
from __future__ import annotations

import collections
import types

from .contenu import content_type
from .favoris import favorite_of
from .filtres import _reject, _scan
from .profils import effective

ALREADY = "déjà dans la seedbox"


def simulate(cfg: dict, c411, state, pages: int = 2) -> dict:
    args = types.SimpleNamespace(rattrapage=False, pages=max(1, min(pages, 6)), boucle=300, dry_run=True)
    cats: dict[str, dict] = {}
    for it in _scan(c411, args, cfg):
        cat = it.get("category") or "?"
        row = cats.setdefault(cat, {"categorie": cat, "type": content_type(cat, it["title"]), "vus": 0,
                                    "acceptes": 0, "refus": collections.Counter(), "exemples": [],
                                    "favoris": 0})
        row["vus"] += 1
        if it["infohash"] and state is not None and state.has(it["infohash"]):
            row["refus"][ALREADY] += 1
            continue
        eff, _ = effective(cfg, cat)
        reason = _reject(it, eff)
        fav = favorite_of(it["title"], cfg.get("favoris") or [])
        if reason and fav and reason != "trop gros":
            reason = None  # un favori passe outre les filtres (sauf la taille maximum)
        if reason:
            row["refus"][reason] += 1
            continue
        row["acceptes"] += 1
        row["favoris"] += bool(fav)
        if len(row["exemples"]) < 3:
            row["exemples"].append({"titre": it["title"], "taille": it["size"], "seeders": it["seeders"],
                                    "leechers": it["leechers"], "favori": fav})
    rows = sorted(cats.values(), key=lambda r: (-r["acceptes"], -r["vus"]))
    for r in rows:
        r["refus"] = [{"raison": k, "nombre": v} for k, v in r["refus"].most_common()]
    return {"categories": rows, "vus": sum(r["vus"] for r in rows), "acceptes": sum(r["acceptes"] for r in rows),
            "pages": args.pages}

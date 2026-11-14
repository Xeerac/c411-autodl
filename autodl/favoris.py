"""Favoris (FAVORIS) : auteurs, séries de BD ou de mangas à suivre en priorité.

Un torrent dont le titre contient un favori :
- passe en tête de la file du passage ;
- est accepté même s'il ne remplit pas les filtres habituels (complétés, seeders, formats…), SAUF la taille
  maximum ; la protection du ratio, le budget du jour et l'espace disque s'appliquent toujours ;
- est signalé par une notification « favori ».
En plus des derniers torrents, chaque favori est cherché sur c411 (une page) à chaque passage.

La comparaison ignore les majuscules, les accents et la ponctuation des titres (« One.Piece.T105 »
correspond au favori « one piece »).
"""
from __future__ import annotations

import re
import unicodedata

MAX_SEARCHES = 15  # recherches de favoris par passage, au plus


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return " " + " ".join(re.split(r"[^a-z0-9]+", text)).strip() + " "


def favorite_of(title: str, favorites: list[str]) -> str | None:
    """Le favori présent dans le titre (mots entiers, dans l'ordre), ou None."""
    hay = normalize(title)
    for fav in favorites:
        needle = normalize(fav)
        if needle.strip() and needle in hay:
            return fav
    return None


def scan_favorites(c411, cfg: dict):
    """Résultats de la recherche de chaque favori dans les catégories surveillées (première page)."""
    for fav in (cfg.get("favoris") or [])[:MAX_SEARCHES]:
        try:
            items = c411.search(cfg["cats"], 0, cfg["page_size"], fav)
        except Exception:
            continue
        yield from items

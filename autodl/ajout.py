"""Recherche sur c411 et ajout manuel d'un torrent (interface et bot Discord).

L'ajout manuel applique les mêmes protections que le passage automatique : torrent déjà présent, espace
disque, protection du ratio (sauf freeleech), budget du jour. Seuls les filtres (complétés, seeders,
formats…) ne s'appliquent pas : c'est toi qui choisis le torrent.
"""
from __future__ import annotations

import hashlib
import threading
import time

from .c411 import freeleech_sources
from .commun import _human, infohash_of, log
from .contenu import content_type, qbit_category
from .profils import Budget, effective

CACHE_TTL = 30 * 60
_results: dict[str, tuple[float, dict]] = {}
_lock = threading.Lock()


def _key(it: dict) -> str:
    return it.get("infohash") or hashlib.sha1((it.get("link") or it["title"]).encode()).hexdigest()


def search(cfg: dict, ctx: dict, query: str, all_categories: bool = False, limit: int = 50) -> list[dict]:
    """Résultats de c411 pour cette recherche (dans les catégories surveillées, ou toutes)."""
    query = (query or "").strip()
    if len(query) < 2:
        return []
    cats = "" if all_categories else cfg["cats"]
    items = ctx["c411"].search(cats, 0, limit, query)
    state = ctx.get("state")
    out = []
    now = time.time()
    with _lock:
        for k in [k for k, (t, _) in _results.items() if now - t > CACHE_TTL]:
            _results.pop(k, None)
        for it in items:
            key = _key(it)
            _results[key] = (now, it)
            out.append({"id": key, "titre": it["title"], "taille": it["size"], "taille_txt": _human(it["size"]),
                        "seeders": it["seeders"], "leechers": it["leechers"], "completes": it["completed"],
                        "categorie": it.get("category", ""), "type": content_type(it.get("category", ""), it["title"]),
                        "freeleech": it.get("dl_factor") == 0, "lien": it.get("page") or "",
                        "present": bool(it.get("infohash") and state is not None and state.has(it["infohash"]))})
    return out


def cached(result_id: str) -> dict | None:
    with _lock:
        entry = _results.get(result_id)
    return entry[1] if entry and time.time() - entry[0] <= CACHE_TTL else None


def manual_add(cfg: dict, ctx: dict, it: dict, source: str = "interface") -> dict:
    """Ajoute ce torrent à qBittorrent. Retourne {"ok", "message"}."""
    qbit, c411, state = ctx["qbit"], ctx["c411"], ctx["state"]
    qbit.login(quiet=True)
    h = it.get("infohash")
    if h and (h in qbit.hashes() or state.has(h)):
        return {"ok": False, "message": "Ce torrent est déjà dans la seedbox."}
    free = qbit.free_space()
    if free >= 0 and it["size"] > free - cfg["min_free_gb"] * 1024**3:
        return {"ok": False, "message": f"Pas assez d'espace (il faut garder {cfg['min_free_gb']} Go libres)."}

    counted = int(it["size"] * it.get("dl_factor", 1.0))
    if cfg.get("profile_key") and (cfg["min_ratio"] > 0 or cfg.get("fl_mode")):
        ratio, up, down, allowed = ctx["profile"].ratio()
        if not allowed:
            return {"ok": False, "message": "c411 bloque les téléchargements sur ton compte."}
        if freeleech_sources(getattr(ctx["profile"], "last_profile", None)):
            counted = 0  # freeleech sur le compte : ne compte pas
        if cfg["min_ratio"] > 0 and counted and up / (down + counted) <= cfg["min_ratio"]:
            return {"ok": False, "message": f"Refusé : ton ratio passerait à {up / (down + counted):.2f}, sous ton "
                                            f"minimum de {cfg['min_ratio']:.2f}."}
    eff, profile = effective(cfg, it.get("category", ""))
    budget = Budget(ctx["tracking"]) if ctx.get("tracking") is not None else None
    refused = budget.refuse(cfg, eff, profile, counted) if budget else None
    if refused:
        return {"ok": False, "message": f"Refusé : {refused}."}

    data = c411.download(it["link"])
    h = h or infohash_of(data)
    if h in qbit.hashes() or state.has(h):
        return {"ok": False, "message": "Ce torrent est déjà dans la seedbox."}
    kind = content_type(it.get("category", ""), it["title"])
    category = qbit_category(kind, cfg)
    known = ctx.setdefault("categories_ok", set())
    if category not in known:
        qbit.ensure_category(category, cfg["qbit_savepath"])
        known.add(category)
    qbit.add(f"{h}.torrent", data, category, cfg["qbit_tags"], cfg["qbit_savepath"], cfg["qbit_paused"])
    state.add(h, it["title"], kind, it["size"])
    state.save()
    if budget:
        budget.spend(profile, counted)
    log.info("+ %s (%s) ajouté à la main depuis %s", it["title"], _human(it["size"]), source)
    if ctx.get("notifier"):
        page = f" · [page c411]({it['page']})" if it.get("page") else ""
        ctx["notifier"].send(f"📥 **Ajouté à la main** ({source}) : {it['title']}\n{_human(it['size'])} · "
                             f"{it['seeders']} seeders{page}", kind="ajout")
    return {"ok": True, "message": f"Ajouté : {it['title']} ({_human(it['size'])}), rangé dans {category}."}

"""Récaps hebdomadaire (le lundi) et mensuel (le 1er), à l'heure du bilan (RECAP_HEBDO, RECAP_MENSUEL).

Sur la période écoulée : évolution du ratio, envoyé et reçu (relevés quotidiens), torrents ajoutés par type,
catégorie qui a le plus envoyé, et les 5 torrents qui ont le plus envoyé (depuis le récap précédent).
"""
from __future__ import annotations

import datetime
import time

from .commun import _human, log
from .contenu import guess_type

PERIODS = {"hebdo": ("Récap de la semaine", "📅", 7), "mensuel": ("Récap du mois", "🗓️", None)}
COLOR = 0x9B59B6


def _due(kind: str, today: datetime.date) -> bool:
    return today.weekday() == 0 if kind == "hebdo" else today.day == 1


def _start(kind: str, today: datetime.date) -> datetime.date:
    if kind == "hebdo":
        return today - datetime.timedelta(days=7)
    first = today.replace(day=1)
    return (first - datetime.timedelta(days=1)).replace(day=1)  # 1er du mois précédent


def build(kind: str, today: datetime.date, releves: list[dict], state, torrents: list[dict], own_tag: str,
          snapshot: dict | None) -> dict:
    title, emoji, _ = PERIODS[kind]
    start = _start(kind, today)
    s_key, e_key = start.isoformat(), today.isoformat()
    ordered = sorted(releves, key=lambda r: r["jour"])
    # Départ : le dernier relevé pris au plus tard le premier jour de la période (sinon le premier de la période)
    before = [r for r in ordered if r["jour"] <= s_key]
    inside = [r for r in ordered if s_key < r["jour"] <= e_key]
    period = before[-1:] + inside
    fields = []
    if len(period) >= 2:
        a, b = period[0], period[-1]
        delta = b["ratio"] - a["ratio"]
        fields += [{"name": "⚖️ Ratio", "value": f"{a['ratio']:.2f} → **{b['ratio']:.2f}** ({delta:+.2f})", "inline": True},
                   {"name": "📤 Envoyé", "value": f"**{_human(max(b['envoye'] - a['envoye'], 0))}**", "inline": True},
                   {"name": "📥 Reçu", "value": _human(max(b["recu"] - a["recu"], 0)), "inline": True}]
        ta, tb = a.get("types") or {}, b.get("types") or {}
        best = sorted(((k, tb[k]["envoye"] - ta[k]["envoye"]) for k in tb if k in ta), key=lambda x: -x[1])
        if best and best[0][1] > 0:
            fields.append({"name": "🏅 Catégorie qui a le plus envoyé",
                           "value": f"**{best[0][0]}** : {_human(best[0][1])}", "inline": False})

    counts: dict[str, int] = {}
    for entry in state.seen.values():
        day = entry.get("added", "")[:10]
        if s_key <= day < e_key:
            kind_ = entry.get("type") or guess_type(entry.get("title", ""))
            counts[kind_] = counts.get(kind_, 0) + 1
    if counts:
        detail = " · ".join(f"{k} {n}" for k, n in sorted(counts.items(), key=lambda x: -x[1]))
        fields.append({"name": "➕ Ajouts", "value": f"**{sum(counts.values())}** ({detail})"[:1024], "inline": False})

    own = [t for t in torrents if own_tag in [x.strip() for x in t.get("tags", "").split(",")]]
    if snapshot:
        gains = sorted(((int(t.get("uploaded", 0)) - int(snapshot.get(t["hash"].lower(), 0)), t) for t in own),
                       key=lambda x: -x[0])[:5]
        lines = [f"**{_human(g)}** · {t.get('name', '?')[:70]}" for g, t in gains if g > 0]
        if lines:
            fields.append({"name": "🏆 Ce qui a le plus envoyé", "value": "\n".join(lines)[:1024], "inline": False})
    return {"title": f"{emoji} {title}",
            "description": f"Du {start.strftime('%d/%m/%Y')} au {today.strftime('%d/%m/%Y')}",
            "color": COLOR, "fields": fields or [{"name": "Pas encore de données",
                                                  "value": "Les relevés quotidiens remplissent ce récap au fil des jours.",
                                                  "inline": False}]}


def maybe_recaps(args, cfg: dict, ctx: dict, now: float | None = None, force: str | None = None) -> list[str]:
    """Envoie les récaps dus aujourd'hui (une seule fois). force="hebdo" ou "mensuel" : tout de suite."""
    if args.dry_run and not force:
        return []
    now = now or time.time()
    today = datetime.date.fromtimestamp(now)
    local = time.localtime(now)
    tracking = ctx["tracking"]
    sent = []
    # Premier lancement d'un récap : on note tout de suite l'envoyé de chaque torrent, pour que le premier récap
    # puisse déjà dire ce qui a le plus envoyé sur la période
    for kind in PERIODS:
        if cfg.get("recap_hebdo" if kind == "hebdo" else "recap_mensuel") and not tracking.data.get(f"recap_{kind}_snap"):
            try:
                ctx["qbit"].login(quiet=True)
                tracking.data[f"recap_{kind}_snap"] = {t["hash"].lower(): int(t.get("uploaded", 0))
                                                       for t in ctx["qbit"].torrents(tag=cfg["own_tag"])}
                tracking.save()
            except Exception as e:
                log.debug("Récap %s : relevé de départ impossible (%s)", kind, e)
    for kind in PERIODS:
        enabled = cfg.get("recap_hebdo" if kind == "hebdo" else "recap_mensuel")
        if force != kind and (not enabled or not _due(kind, today) or local.tm_hour < cfg["bilan_heure"]
                              or tracking.data.get(f"recap_{kind}_date") == today.isoformat()):
            continue
        try:
            qbit = ctx["qbit"]
            qbit.login(quiet=True)
            torrents = qbit.torrents(tag=cfg["own_tag"])
            from .releves import Releves
            releves = (ctx.get("releves") or Releves()).items
            embed = build(kind, today, releves, ctx["state"], torrents, cfg["own_tag"],
                          tracking.data.get(f"recap_{kind}_snap"))
        except Exception as e:
            log.warning("Récap %s impossible : %s", kind, e)
            continue
        if ctx.get("notifier"):
            ctx["notifier"].send(embed["title"] + "\n" + embed["description"], embed=embed, kind="recap")
        log.info("%s envoyé", embed["title"][2:].strip())
        if not force:
            tracking.data[f"recap_{kind}_date"] = today.isoformat()
            tracking.data[f"recap_{kind}_snap"] = {t["hash"].lower(): int(t.get("uploaded", 0)) for t in torrents}
            tracking.save()
        sent.append(kind)
    return sent

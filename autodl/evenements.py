"""Centre des alertes : l'historique des messages importants (ajouts, retraits, alertes, pauses, récaps…).

Chaque notification envoyée (Discord, Telegram) est aussi enregistrée ici, même sans notification configurée,
pour être consultée dans l'interface (page « Alertes »). Les 300 dernières sont gardées dans
donnees/evenements.json.
"""
from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path

from .commun import DATA, _save_json

MAX_EVENTS = 300
LABELS = {
    "ajout": "Ajouts", "favori": "Favoris", "retrait": "Retraits", "bilan": "Bilans", "profil": "Profil",
    "recap": "Récaps", "disque": "Espace disque", "tracker": "Tracker c411", "ssl": "Certificat SSL",
    "hitrun": "Hit & Run", "ratio": "Pauses ratio", "panne": "Pannes", "freeleech": "Freeleech",
    "connexion": "Connexions", "autre": "Autres",
}
# Messages envoyés sans type : on le déduit de l'emoji de tête
BY_EMOJI = (("⏸️", "ratio"), ("▶️", "ratio"), ("🎉", "freeleech"), ("🔚", "freeleech"), ("🔐", "connexion"),
            ("📥", "ajout"), ("⭐", "favori"), ("🗑️", "retrait"), ("💤", "retrait"), ("📊", "bilan"))


def _kind_of(text: str, kind: str | None) -> str | None:
    if kind:
        return kind
    first = text.lstrip()
    if "test" in first[:60].lower():
        return None  # messages de test : pas dans l'historique
    if "panne" in first[:80].lower() or "fonctionne à nouveau" in first[:80].lower():
        return "panne"
    return next((k for emoji, k in BY_EMOJI if first.startswith(emoji)), "autre")


class EventLog:
    def __init__(self, path: Path | None = None):
        self.path = path or DATA / "evenements.json"
        self._lock = threading.Lock()

    def _load(self) -> list[dict]:
        try:
            return json.loads(self.path.read_text(encoding="utf-8")).get("evenements", [])
        except (OSError, ValueError):
            return []

    def record(self, text: str, kind: str | None = None, embed: dict | None = None) -> dict | None:
        kind = _kind_of(text, kind)
        if kind is None:
            return None
        first, _, rest = text.partition("\n")
        title = re.sub(r"\*\*", "", (embed or {}).get("title") or first).strip()
        detail = re.sub(r"\*\*", "", rest).strip()
        entry = {"ts": time.time(), "type": kind, "titre": title[:200], "detail": detail[:1500]}
        with self._lock:
            events = self._load()
            events.append(entry)
            self.path.parent.mkdir(parents=True, exist_ok=True)
            _save_json(self.path, {"version": 1, "evenements": events[-MAX_EVENTS:]})
        return entry

    def list(self) -> list[dict]:
        with self._lock:
            return list(reversed(self._load()))


EVENTS = EventLog()

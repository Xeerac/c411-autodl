"""Tests de l'ajout manuel (recherche), du centre des alertes et des actions sur un torrent. Aucun accès réseau."""
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from test_c411_autodl import GB, MB, FakeC411, FakeProfile, FakeQbit, base_cfg, item, m, tor  # noqa: E402
from test_interface import HAS_WEB, WebCase  # noqa: E402

from autodl import ajout, discord_bot, evenements  # noqa: E402
from autodl.notifications import Notifier  # noqa: E402

if HAS_WEB:
    from fastapi.testclient import TestClient


class TestHistorique(unittest.TestCase):
    def setUp(self):
        self.log = evenements.EventLog(Path(tempfile.mkdtemp()) / "e.json")

    def test_types_deduits_et_tests_ignores(self):
        self.log.record("⏸️ c411-autodl en pause : ratio 3.6")
        self.log.record("🗑️ **Supprimé de c411** (x) : Livre")
        self.log.record("⚠️ **c411-autodl en panne** : 3 passages")
        self.log.record("✅ **c411-autodl** : test de notification")
        self.log.record("📊 bilan", kind="bilan", embed={"title": "📊 Bilan quotidien"})
        events = self.log.list()
        self.assertEqual([e["type"] for e in events], ["bilan", "panne", "retrait", "ratio"])  # le plus récent d'abord
        self.assertEqual(events[0]["titre"], "📊 Bilan quotidien")
        self.assertNotIn("**", events[2]["titre"])

    def test_limite(self):
        for i in range(evenements.MAX_EVENTS + 20):
            self.log.record(f"📥 ajout {i}", kind="ajout")
        self.assertEqual(len(self.log.list()), evenements.MAX_EVENTS)

    def test_le_notifier_enregistre_meme_sans_discord(self):
        n = Notifier("", "", "", True, None, self.log)
        self.assertFalse(n.enabled)
        n.send("⭐ **Favori ajouté** : One Piece", kind="favori")
        self.assertEqual(self.log.list()[0]["type"], "favori")


class TestAjoutManuel(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def ctx(self, items, up=500 * GB, down=100 * GB, torrents=None):
        return dict(c411=FakeC411(items), profile=FakeProfile(up, down), qbit=FakeQbit(torrents or []),
                    state=m.State(self.tmp / "s.json"), tracking=m.Tracking(self.tmp / "t.json"), notifier=mock.Mock())

    def test_recherche_puis_ajout(self):
        it = item(title="One.Piece.T105.[CBZ]-X", infohash="op", completed=0, seeders=80)
        ctx = self.ctx([it])
        results = ajout.search(base_cfg(), ctx, "one piece")
        self.assertEqual(results[0]["titre"], it["title"])
        result = ajout.manual_add(base_cfg(), ctx, ajout.cached(results[0]["id"]), "test")
        self.assertTrue(result["ok"], result)  # les filtres (complétés, seeders) ne s'appliquent pas
        self.assertEqual(ctx["qbit"].added, [("op.torrent", "c411-ebook")])
        self.assertTrue(ctx["state"].has("op"))
        self.assertEqual(ctx["notifier"].send.call_args.kwargs["kind"], "ajout")
        self.assertTrue(ajout.search(base_cfg(), ctx, "one piece")[0]["present"])
        self.assertFalse(ajout.manual_add(base_cfg(), ctx, it, "test")["ok"])  # déjà présent

    def test_protection_du_ratio(self):
        it = item(title="Gros", infohash="g", size=20 * GB)
        result = ajout.manual_add(base_cfg(min_ratio=2.0), self.ctx([it], up=210 * GB, down=100 * GB), it, "test")
        self.assertFalse(result["ok"])
        self.assertIn("ratio", result["message"])
        free = item(title="Gratuit", infohash="f", size=20 * GB, dl_factor=0.0)
        self.assertTrue(ajout.manual_add(base_cfg(min_ratio=2.0), self.ctx([free], up=210 * GB, down=100 * GB),
                                         free, "test")["ok"])

    def test_budget_du_jour(self):
        it = item(title="L", infohash="l", size=5 * GB)
        result = ajout.manual_add(base_cfg(budget_day=2 * GB), self.ctx([it]), it, "test")
        self.assertFalse(result["ok"])
        self.assertIn("budget", result["message"])

    def test_recherche_trop_courte(self):
        self.assertEqual(ajout.search(base_cfg(), self.ctx([]), "a"), [])

    def test_embed_discord(self):
        e = discord_bot.recherche_embed("one piece", [{"titre": "One Piece T1", "taille_txt": "50 Mo", "seeders": 3,
                                                       "leechers": -1, "type": "bd", "present": True,
                                                       "freeleech": False}])
        self.assertIn("déjà présent", e["description"])
        self.assertIn("? L", e["description"])


@unittest.skipUnless(HAS_WEB, "dépendances de l'interface absentes")
class TestPagesEtapeB(WebCase):
    def make(self, torrents):
        from autodl.web.app import create_app
        engine = types.SimpleNamespace(
            cfg=base_cfg(), read_only=False, snapshot=self.engine.snapshot,
            ctx={"qbit": FakeQbit(torrents), "state": m.State(self.tmp / "s.json")},
            exclusive=lambda func, *a, **k: func(*a, **k))
        self.client = TestClient(create_app(engine, self.auth, self.store), base_url="http://localhost")
        self.install()
        page = self.client.get("/ajouts")
        return re.search(r'name="csrf" content="([^"]+)"', page.text).group(1), engine

    def test_actions_seulement_sur_les_torrents_du_programme(self):
        torrents = [tor("a"), tor("b", tags="cross-seed")]
        csrf, engine = self.make(torrents)
        h = {"X-CSRF-Token": csrf}
        r = self.client.post("/api/torrent/b/retirer_fichiers", headers=h).json()
        self.assertFalse(r["ok"])  # pas le tag du programme : on n'y touche pas
        self.assertEqual(engine.ctx["qbit"].actions, [])
        self.assertTrue(self.client.post("/api/torrent/a/retirer", headers=h).json()["ok"])
        self.assertEqual(engine.ctx["qbit"].actions, [("delete", "a", False)])
        self.assertEqual(self.client.post("/api/torrent/a/inconnue", headers=h).status_code, 404)
        self.assertEqual(self.client.post("/api/torrent/a/retirer").status_code, 403)  # sans jeton

    def test_pages(self):
        self.make([])
        for url in ("/alertes", "/recherche"):
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertIn("evenements", self.client.get("/api/alertes").json())


if __name__ == "__main__":
    unittest.main()

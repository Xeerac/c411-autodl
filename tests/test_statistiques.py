"""Tests de la page Statistiques et des récaps de la semaine et du mois. Aucun accès réseau."""
import datetime
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from test_c411_autodl import GB, MB, FakeQbit, args, base_cfg, m, tor  # noqa: E402

from autodl import recaps, statistiques  # noqa: E402

RELEVES = [
    {"jour": "2026-10-30", "ratio": 2.5, "envoye": 1000 * GB, "recu": 400 * GB},
    {"jour": "2026-10-31", "ratio": 2.6, "envoye": 1040 * GB, "recu": 401 * GB},
    {"jour": "2026-11-01", "ratio": 2.7, "envoye": 1100 * GB, "recu": 402 * GB,
     "types": {"bd": {"n": 1, "taille": 1, "envoye": 100 * GB}, "ebook": {"n": 1, "taille": 1, "envoye": 10 * GB}}},
    {"jour": "2026-11-09", "ratio": 3.4, "envoye": 1500 * GB, "recu": 410 * GB,
     "types": {"bd": {"n": 1, "taille": 1, "envoye": 300 * GB}, "ebook": {"n": 1, "taille": 1, "envoye": 30 * GB}}},
]


def state_with(entries):
    s = m.State(Path(tempfile.mkdtemp()) / "s.json")
    for h, title, kind, size, added in entries:
        s.add(h, title, kind, size)
        s.seen[h]["added"] = added
    return s


class TestStatistiques(unittest.TestCase):
    def test_par_mois(self):
        months = statistiques.by_month(RELEVES)
        self.assertEqual([m_["mois"] for m_ in months], ["2026-10", "2026-11"])
        self.assertEqual(months[0]["envoye"], 40 * GB)            # 30 → 31 octobre
        self.assertEqual(months[1]["envoye"], 460 * GB)           # 31 oct. → 1er nov. → 9 nov.
        self.assertEqual(months[1]["ratio"], 3.4)
        self.assertEqual(months[1]["libelle"], "nov. 2026")

    def test_categories_et_top(self):
        state = state_with([("a", "BD.A", "bd", 100 * MB, "2026-10-01 10:00:00"),
                            ("b", "Livre.B", "ebook", 10 * MB, "2026-11-02 10:00:00"),
                            ("c", "Livre.C", "ebook", 10 * MB, "2026-11-03 10:00:00")])
        torrents = [tor("a", size=100 * MB, uploaded=900 * MB), tor("b", size=10 * MB, uploaded=5 * MB),
                    tor("c", size=10 * MB, uploaded=0), tor("z", tags="cross-seed", size=GB, uploaded=50 * GB)]
        d = statistiques.compute(RELEVES, state, torrents, "autodl")
        cats = {c["type"]: c for c in d["categories"]}
        self.assertEqual(cats["bd"]["rendement"], 9.0)
        self.assertEqual((cats["ebook"]["torrents"], cats["ebook"]["sans_envoi"]), (2, 1))
        self.assertEqual(cats["bd"]["depuis"], "2026-10-01")
        self.assertEqual([t["hash"] for t in d["top"]], ["a", "b", "c"])  # le cross-seed n'est pas compté
        self.assertEqual(d["totaux"]["ajoutes"], 3)
        self.assertEqual({r["mois"]: r["total"] for r in d["ajouts_par_mois"]}, {"2026-10": 1, "2026-11": 2})


class TestRecaps(unittest.TestCase):
    def test_echeances(self):
        monday, other = datetime.date(2026, 11, 9), datetime.date(2026, 11, 10)
        self.assertTrue(recaps._due("hebdo", monday))
        self.assertFalse(recaps._due("hebdo", other))
        self.assertTrue(recaps._due("mensuel", datetime.date(2026, 12, 1)))
        self.assertEqual(recaps._start("mensuel", datetime.date(2026, 12, 1)), datetime.date(2026, 11, 1))

    def test_contenu_du_recap(self):
        state = state_with([("a", "BD.A", "bd", MB, "2026-11-05 10:00:00"), ("b", "Livre.B", "ebook", MB, "2026-11-06 10:00:00")])
        torrents = [tor("a", uploaded=30 * GB), tor("b", uploaded=2 * GB)]
        e = recaps.build("hebdo", datetime.date(2026, 11, 9), RELEVES, state, torrents, "autodl", {"a": 10 * GB, "b": 2 * GB})
        values = {f["name"]: f["value"] for f in e["fields"]}
        self.assertIn("2.70 → **3.40** (+0.70)", values["⚖️ Ratio"])
        self.assertIn("400.00 Go", values["📤 Envoyé"])
        self.assertIn("**bd**", values["🏅 Catégorie qui a le plus envoyé"])
        self.assertIn("**2**", values["➕ Ajouts"])
        self.assertIn("20.00 Go", values["🏆 Ce qui a le plus envoyé"])
        self.assertNotIn("Livre.B", values["🏆 Ce qui a le plus envoyé"])  # rien envoyé sur la période

    def test_envoi_une_fois_le_bon_jour(self):
        tmp = Path(tempfile.mkdtemp())
        notifier = mock.Mock()
        ctx = {"qbit": FakeQbit([tor("a", uploaded=GB)]), "tracking": m.Tracking(tmp / "t.json"),
               "state": state_with([]), "notifier": notifier, "releves": mock.Mock(items=RELEVES)}
        cfg = base_cfg(recap_hebdo=True, recap_mensuel=True, bilan_heure=0)
        monday = time.mktime(datetime.datetime(2026, 11, 9, 9, 0).timetuple())
        self.assertEqual(recaps.maybe_recaps(args(), cfg, ctx, now=monday), ["hebdo"])
        self.assertEqual(notifier.send.call_args.kwargs["kind"], "recap")
        self.assertEqual(recaps.maybe_recaps(args(), cfg, ctx, now=monday), [])  # déjà envoyé
        self.assertIn("recap_mensuel_snap", ctx["tracking"].data)  # point de départ du mois noté
        tuesday = monday + 86400
        self.assertEqual(recaps.maybe_recaps(args(), cfg, ctx, now=tuesday), [])


if __name__ == "__main__":
    unittest.main()

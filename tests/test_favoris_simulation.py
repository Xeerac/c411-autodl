"""Tests des favoris, du simulateur de filtres et de la marge avant la pause. Aucun accès réseau."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from test_c411_autodl import GB, MB, FakeC411, FakeProfile, FakeQbit, args, base_cfg, item, m  # noqa: E402

from autodl import engine as engine_mod  # noqa: E402
from autodl import favoris, simulation  # noqa: E402


class TestFavoris(unittest.TestCase):
    def test_correspondance(self):
        favs = ["one piece", "Junji Ito", "astérix"]
        self.assertEqual(favoris.favorite_of("One.Piece.T105.FR.[CBZ]-NOTAG", favs), "one piece")
        self.assertEqual(favoris.favorite_of("Froid Glacial (Junji Ito) (2025)", favs), "Junji Ito")
        self.assertEqual(favoris.favorite_of("Asterix.Tome.40.[CBR]", favs), "astérix")  # accents ignorés
        self.assertIsNone(favoris.favorite_of("Ones.Piecework.T1", favs))  # mots entiers seulement
        self.assertIsNone(favoris.favorite_of("Autre BD", []))


class TestPassageAvecFavoris(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def run_pass(self, items, **over):
        notifier = mock.Mock()
        ctx = dict(c411=FakeC411(items), profile=FakeProfile(500 * GB, 100 * GB), qbit=FakeQbit(), notifier=notifier,
                   state=m.State(self.tmp / "s.json"), tracking=m.Tracking(self.tmp / "t.json"))
        m.run_once(args(), base_cfg(**over), ctx)
        return [fn for fn, _ in ctx["qbit"].added], notifier, ctx

    def test_favori_passe_outre_les_filtres_et_en_premier(self):
        items = [item(title="Livre.Normal.[EPUB]-X", infohash="n"),
                 item(title="One.Piece.T105.[CBZ]-X", infohash="f", completed=0, seeders=50)]
        added, notifier, _ = self.run_pass(items, favoris=["one piece"], fav_search=False, max_seeders=20,
                                           formats=["epub"])
        self.assertEqual(added, ["f.torrent", "n.torrent"])  # favori en tête, malgré complétés, seeders, format
        kinds = [c.kwargs.get("kind") for c in notifier.send.call_args_list]
        self.assertIn("favori", kinds)

    def test_favori_trop_gros_refuse(self):
        items = [item(title="One.Piece.Integrale", infohash="g", size=50 * GB)]
        added, _, _ = self.run_pass(items, favoris=["one piece"], fav_search=False, max_size=2 * GB)
        self.assertEqual(added, [])

    def test_recherche_des_favoris(self):
        class C411(FakeC411):
            def search(self, cats, offset, limit, query=""):
                self.cats.append((cats, query))
                if query:
                    return [item(title="One.Piece.T1", infohash="q")]
                return self.items if offset == 0 else []
        c411 = C411([item(title="Autre", infohash="a")])
        ctx = dict(c411=c411, profile=FakeProfile(500 * GB, 100 * GB), qbit=FakeQbit(),
                   state=m.State(self.tmp / "s.json"), tracking=m.Tracking(self.tmp / "t.json"))
        m.run_once(args(), base_cfg(favoris=["one piece"], fav_search=True), ctx)
        self.assertIn(("7020", "one piece"), c411.cats)
        self.assertEqual([fn for fn, _ in ctx["qbit"].added], ["q.torrent", "a.torrent"])


class TestSimulation(unittest.TestCase):
    def test_compte_par_categorie(self):
        items = [item(title="Livre.[EPUB]-X", infohash="a", category="7020"),
                 item(title="Album.FLAC-X", infohash="b", category="3010"),
                 item(title="Album2.FLAC-X", infohash="c", category="3010", completed=0),
                 item(title="Deja.[EPUB]-X", infohash="d", category="7020")]
        state = m.State(Path(tempfile.mkdtemp()) / "s.json")
        state.add("d", "Deja", "ebook", MB)
        result = simulation.simulate(base_cfg(formats=["epub"]), FakeC411(items), state, pages=1)
        rows = {r["categorie"]: r for r in result["categories"]}
        self.assertEqual((rows["7020"]["vus"], rows["7020"]["acceptes"]), (2, 1))
        self.assertEqual({x["raison"] for x in rows["7020"]["refus"]}, {simulation.ALREADY})
        self.assertEqual(rows["3010"]["acceptes"], 0)
        self.assertEqual({x["raison"]: x["nombre"] for x in rows["3010"]["refus"]},
                         {"format non accepté": 1, "complétés": 1})
        self.assertEqual(result["acceptes"], 1)
        # le même réglage avec un profil pour la musique
        result = simulation.simulate(base_cfg(formats=["epub"], profiles={"3010": {"formats": ["flac"]}}),
                                     FakeC411(items), state, pages=1)
        self.assertEqual({r["categorie"]: r["acceptes"] for r in result["categories"]}["3010"], 1)


class TestMarge(unittest.TestCase):
    def test_marge_avant_la_pause(self):
        e = engine_mod.Engine(base_cfg(pages=1, min_ratio=3.7), ctx={"last_transfer": (1900 * GB, 500 * GB)})
        self.assertAlmostEqual(e._margin() / GB, 1900 / 3.7 - 500, places=3)
        e.ctx["last_transfer"] = (1000 * GB, 500 * GB)  # déjà sous le minimum
        self.assertEqual(e._margin(), 0)
        e.cfg = base_cfg(pages=1, min_ratio=0)
        self.assertIsNone(e._margin())


if __name__ == "__main__":
    unittest.main()

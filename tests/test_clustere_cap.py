import unittest

import anlernen


class TestClustereCap(unittest.TestCase):
    def test_cap_raises_on_oversized_pool(self):
        orig = anlernen.CLUSTER_MAX_N
        anlernen.CLUSTER_MAX_N = 2
        try:
            faces = [{"emb": [1.0, 0.0, 0.0, 0.0], "guete": 1.0, "id": str(i)}
                     for i in range(3)]
            with self.assertRaises(ValueError):
                anlernen.clustere(faces)
        finally:
            anlernen.CLUSTER_MAX_N = orig

    def test_small_pool_runs(self):
        faces = [{"emb": [1.0, 0.0, 0.0, 0.0], "guete": 1.0, "id": "a"},
                 {"emb": [0.0, 1.0, 0.0, 0.0], "guete": 1.0, "id": "b"}]
        res = anlernen.clustere(faces, sim=0.99)
        self.assertIsInstance(res, list)


if __name__ == "__main__":
    unittest.main()

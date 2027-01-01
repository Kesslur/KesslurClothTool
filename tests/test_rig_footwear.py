import unittest

import numpy as np

from rig_footwear import footwear_weights


class FootwearWeightsTests(unittest.TestCase):
    def setUp(self):
        self.frame = ([
            (np.array([.16, .06, -.91]), np.array([0, -1]), .154, .41, (4, 5, 3)),
            (np.array([-.16, .06, -.91]), np.array([0, -1]), .154, .41, (16, 17, 15)),
        ], np.array([0, .06]), np.array([-1, 0]))

    def test_heel_and_midsole_stay_on_the_same_foot(self):
        positions = [
            [.16, .12, -.98], [.14, .06, -.99], [.19, -.073, -.96],
            [-.16, .12, -.98], [-.14, .06, -.99], [-.19, -.073, -.96],
        ]
        result = footwear_weights(positions, self.frame)
        self.assertEqual(result, [[(4, 1.)]]*3+[[(16, 1.)]]*3)

    def test_toe_rig_only_bends_the_forefoot(self):
        positions = [[.16, .06-fore, -.96] for fore in (.135, .155, .179, .225)]
        rows = [dict(row) for row in footwear_weights(positions, self.frame)]
        toe = [row.get(5, 0.) for row in rows]
        self.assertEqual(toe[0], 0.)
        self.assertGreater(toe[1], 0.)
        self.assertLess(toe[1], .15)
        self.assertGreater(toe[2], toe[1])
        self.assertEqual(toe[3], 1.)

    def test_only_a_tall_upper_blends_into_the_calf(self):
        positions = [
            [.16, .07, -.956], [.16, .07, -.91], [.16, .07, -.89],
            [.17, .07, -.86], [.18, .07, -.84], [.16, .09, -.83],
            [-.16, .07, -.91], [-.16, .07, -.897],
        ]
        rows = [dict(row) for row in footwear_weights(positions, self.frame)]
        self.assertEqual(rows[0], {4: 1.})
        calf = [row.get(3, 0.) for row in rows[:6]]
        self.assertEqual(calf, sorted(calf))
        self.assertEqual(calf[-1], 1.)
        self.assertGreater(calf[2], calf[1])
        self.assertEqual(rows[6:], [{16: 1.}, {16: 1.}])
        self.assertTrue(all(np.isclose(sum(row.values()), 1) for row in rows))

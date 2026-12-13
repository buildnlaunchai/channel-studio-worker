"""13 Dec 2026 (Dr. Fatima, a Gemini sheet A): the four heads drawn as a 2 x 2 block beside the tall torsos."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
try:
    import parts_sheet as ps
except Exception:  # noqa: BLE001
    ps = None


def box(x0, y0, x1, y1):
    return {"box": [x0, y0, x1, y1], "area": (x1 - x0) * (y1 - y0) * 0.6, "labels": []}


# the measured boxes of the sheet (1664 x 2496)
SHEET = ([box(81, 79, 312, 420), box(373, 79, 608, 420), box(81, 445, 312, 788), box(373, 445, 608, 788),   # heads 2 x 2 (a stack of like pieces)
          box(675, 79, 956, 788), box(998, 79, 1267, 788), box(1317, 79, 1580, 470)]                       # torsos, hips
         + [box(x0, 839, x1, 1231) for x0, x1 in ((115, 226), (400, 502), (677, 814), (990, 1100), (1285, 1466))]
         + [box(x0, 1277, x1, 1467) for x0, x1 in ((116, 217), (309, 406), (507, 643), (718, 822))]
         + [box(90 + 220 * i, 1529, 250 + 220 * i, 1638) for i in range(7)]
         + [box(99 + 200 * i, 1725, 231 + 200 * i, 1785) for i in range(6)]
         + [box(99 + 150 * i, 1861, 225 + 150 * i, 1962) for i in range(9)]
         + [box(95 + 160 * i, 2029, 242 + 160 * i, 2122) for i in range(5)])


@unittest.skipIf(ps is None, "needs numpy and scipy")
class StackedHeads(unittest.TestCase):
    def test_heads_in_a_block_beside_the_torsos_are_two_rows(self):
        expected = [len(p) for _r, p in ps.LAYOUT_V3]
        rows, _bands = ps.rows_of(SHEET, expected)
        self.assertIsNotNone(rows)
        self.assertEqual([len(r) for r in rows[:4]], [5, 2, 5, 4])
        self.assertEqual(sorted(b["box"][0] for b in rows[1]), [81, 373])      # the two heads with faces

    def test_a_normal_sheet_is_read_as_before(self):
        normal = ([box(100 + 300 * i, 50, 300 + 300 * i, 500) for i in range(5)]
                  + [box(100 + 300 * i, 560, 300 + 300 * i, 800) for i in range(2)]) + SHEET[7:]
        expected = [len(p) for _r, p in ps.LAYOUT_V3]
        rows, _ = ps.rows_of(normal, expected)
        self.assertEqual([len(r) for r in rows[:4]], [5, 2, 5, 4])


if __name__ == "__main__":
    unittest.main()

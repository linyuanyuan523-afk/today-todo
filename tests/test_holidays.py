import unittest
from datetime import date

from jinrish.holidays import festival_of


class FestivalTest(unittest.TestCase):
    def test_christmas(self):
        icon, name, tip = festival_of(date(2026, 12, 25))
        self.assertEqual(name, "圣诞节")
        self.assertIn("放松", tip)

    def test_spring_festival_years(self):
        self.assertEqual(festival_of(date(2026, 2, 17))[1], "春节")
        self.assertEqual(festival_of(date(2027, 2, 6))[1], "春节")
        self.assertEqual(festival_of(date(2028, 1, 26))[1], "春节")
        self.assertEqual(festival_of(date(2027, 2, 5))[1], "除夕")

    def test_lunar_and_solar_terms(self):
        self.assertEqual(festival_of(date(2026, 9, 25))[1], "中秋节")
        self.assertEqual(festival_of(date(2026, 4, 5))[1], "清明节")
        self.assertEqual(festival_of(date(2026, 12, 22))[1], "冬至")
        self.assertEqual(festival_of(date(2027, 1, 15))[1], "腊八节")

    def test_parents_days(self):
        self.assertEqual(festival_of(date(2026, 5, 10))[1], "母亲节")
        self.assertEqual(festival_of(date(2026, 6, 21))[1], "父亲节")

    def test_ordinary_day_is_none(self):
        self.assertIsNone(festival_of(date(2026, 12, 27)))
        self.assertIsNone(festival_of(date(2026, 12, 26)))
        self.assertIsNone(festival_of(date(2026, 12, 28)))


if __name__ == "__main__":
    unittest.main()

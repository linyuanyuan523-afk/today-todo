import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from jinrish.app import FUTURE_CHIPS
from jinrish.todos import TodoStore, three_days

TODAY = date(2026, 12, 28)
NEW_YEAR = date(2027, 1, 1)


class FuturePlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = TodoStore(Path(self.tmp.name) / "todos.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_add_future_lands_in_that_day_bucket(self):
        item = self.store.add_future(NEW_YEAR, "元旦小计划\n去看日出", today=TODAY)
        self.assertIsNotNone(item)
        self.assertTrue(item["future"])
        self.assertEqual([x["text"] for x in self.store.list_day(NEW_YEAR)],
                         ["元旦小计划\n去看日出"])
        # 到那天：三栏的今日就是它
        _y, today_col, _t = three_days(NEW_YEAR)
        self.assertEqual(self.store.counts(today_col), (0, 1))
        # 提前一天：出现在明日栏
        _y, _c, tomorrow_col = three_days(NEW_YEAR - timedelta(days=1))
        self.assertEqual(self.store.counts(tomorrow_col), (0, 1))

    def test_add_future_rejects_today_and_past(self):
        self.assertIsNone(self.store.add_future(TODAY, "x", today=TODAY))
        self.assertIsNone(self.store.add_future(
            TODAY - timedelta(days=1), "x", today=TODAY))
        self.assertIsNone(self.store.add_future(NEW_YEAR, "  ", today=TODAY))

    def test_future_plans_sorted_with_countdown_and_overdue(self):
        self.store.add_future(NEW_YEAR, "元旦", today=TODAY)
        self.store.add_future(TODAY + timedelta(days=1), "明天事", today=TODAY)
        old = self.store.add(TODAY - timedelta(days=2), "过期计划", future=True)
        done_old = self.store.add(TODAY - timedelta(days=3), "过期已完成",
                                  future=True)
        self.store.toggle(TODAY - timedelta(days=3), done_old["id"])
        self.store.add(TODAY + timedelta(days=5), "普通待办不是计划")
        plans = self.store.future_plans(TODAY)
        self.assertEqual([it["text"] for _d, it in plans],
                         ["过期计划", "明天事", "元旦"])
        self.assertEqual(TodoStore.days_until(NEW_YEAR, TODAY), 4)
        self.assertEqual(TodoStore.days_until(
            TODAY - timedelta(days=2), TODAY), -2)
        self.assertEqual(old["text"], "过期计划")

    def test_reschedule_moves_without_duplicate(self):
        item = self.store.add_future(NEW_YEAR, "元旦", today=TODAY)
        self.store.toggle_star(NEW_YEAR, item["id"])
        moved = self.store.reschedule(NEW_YEAR, item["id"], date(2027, 1, 2))
        self.assertEqual(moved["id"], item["id"])
        self.assertTrue(moved["star"])
        self.assertEqual(self.store.list_day(NEW_YEAR), [])
        self.assertEqual(len(self.store.list_day(date(2027, 1, 2))), 1)
        # 改到同一天不重复
        self.store.reschedule(date(2027, 1, 2), item["id"], date(2027, 1, 2))
        self.assertEqual(len(self.store.list_day(date(2027, 1, 2))), 1)
        self.assertEqual(len(self.store.future_plans(TODAY)), 1)

    def test_carry_keeps_future_marker(self):
        item = self.store.add_future(TODAY + timedelta(days=1), "明天计划",
                                     today=TODAY)
        moved = self.store.carry(TODAY + timedelta(days=1), item["id"], TODAY)
        self.assertTrue(moved["future"])
        self.assertEqual([it["text"] for _d, it in
                          self.store.future_plans(TODAY)], ["明天计划"])

    def test_quick_chips_only_relative_days(self):
        self.assertEqual(FUTURE_CHIPS,
                         (("+1天", 1), ("+3天", 3), ("+7天", 7), ("+30天", 30)))

    def test_persistence_roundtrip(self):
        self.store.add_future(NEW_YEAR, "元旦", today=TODAY)
        again = TodoStore(Path(self.tmp.name) / "todos.json")
        plans = again.future_plans(TODAY)
        self.assertEqual([(d.isoformat(), it["text"]) for d, it in plans],
                         [("2027-01-01", "元旦")])


if __name__ == "__main__":
    unittest.main()

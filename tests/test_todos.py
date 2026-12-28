import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

from jinrish.todos import TodoStore, three_days


class TodoStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "todos.json"
        self.store = TodoStore(self.path)
        self.today = date(2026, 12, 27)

    def tearDown(self):
        self.tmp.cleanup()

    def test_three_days(self):
        y, t, m = three_days(self.today)
        self.assertEqual((y, t, m), (self.today - timedelta(days=1),
                                     self.today,
                                     self.today + timedelta(days=1)))

    def test_add_toggle_edit_delete_persist(self):
        item = self.store.add(self.today, "  写周报 ")
        self.assertEqual(item["text"], "写周报")
        self.assertIsNone(self.store.add(self.today, "   "))
        self.assertEqual(self.store.counts(self.today), (0, 1))
        self.store.toggle(self.today, item["id"])
        self.assertEqual(self.store.counts(self.today), (1, 1))
        self.store.edit(self.today, item["id"], "写月报")
        reloaded = TodoStore(self.path)
        self.assertEqual(reloaded.list_day(self.today)[0]["text"], "写月报")
        self.assertTrue(reloaded.list_day(self.today)[0]["done"])
        reloaded.delete(self.today, item["id"])
        self.assertEqual(reloaded.list_day(self.today), [])

    def test_carry_unfinished_only(self):
        yesterday = self.today - timedelta(days=1)
        a = self.store.add(yesterday, "没做完的事")
        b = self.store.add(yesterday, "做完的事")
        self.store.toggle(yesterday, b["id"])
        self.assertIsNone(self.store.carry(yesterday, b["id"], self.today))
        moved = self.store.carry(yesterday, a["id"], self.today)
        self.assertEqual(moved["carried_from"], yesterday.isoformat())
        self.assertEqual([x["text"] for x in self.store.list_day(yesterday)],
                         ["做完的事"])
        self.assertEqual([x["text"] for x in self.store.list_day(self.today)],
                         ["没做完的事"])


if __name__ == "__main__":
    unittest.main()


class StarAndRepeatTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "todos.json"
        self.store = TodoStore(self.path)
        self.today = date(2026, 12, 27)  # 星期日

    def tearDown(self):
        self.tmp.cleanup()

    def test_star_sorts_to_top_and_persists(self):
        a = self.store.add(self.today, "普通一")
        b = self.store.add(self.today, "重要的事")
        c = self.store.add(self.today, "普通二")
        self.store.toggle_star(self.today, b["id"])
        self.assertEqual([x["text"] for x in self.store.list_day(self.today)],
                         ["重要的事", "普通一", "普通二"])
        reloaded = TodoStore(self.path)
        self.assertTrue(reloaded.list_day(self.today)[0]["star"])
        reloaded.toggle_star(self.today, b["id"])  # 取消标星恢复原序
        self.assertEqual([x["text"] for x in reloaded.list_day(self.today)],
                         ["普通一", "重要的事", "普通二"])
        self.assertFalse(reloaded.toggle_star(self.today, "不存在"))

    def test_daily_repeat_materialize_idempotent(self):
        rule = self.store.add_repeat("19点发视频", "daily", self.today)
        days = three_days(self.today)
        self.assertEqual(self.store.materialize(days), 2)  # 今日+明日，昨日早于 start
        self.assertEqual(self.store.materialize(days), 0)  # 幂等不重复
        self.assertEqual(len(self.store.list_day(self.today)), 1)
        inst = self.store.list_day(self.today)[0]
        self.assertEqual(inst["repeat_id"], rule["id"])
        # 完成实例不删规则，明日实例仍在
        self.store.toggle(self.today, inst["id"])
        self.assertEqual(len(self.store.repeats()), 1)
        self.assertEqual(len(self.store.list_day(days[2])), 1)
        # 跨天：新三天窗口补出后天
        self.assertEqual(self.store.materialize(three_days(days[2])), 1)

    def test_delete_instance_skips_that_day_only(self):
        self.store.add_repeat("晨练", "daily", self.today)
        self.store.materialize(three_days(self.today))
        inst = self.store.list_day(self.today)[0]
        self.store.delete(self.today, inst["id"])
        self.assertEqual(self.store.materialize(three_days(self.today)), 0)
        self.assertEqual(self.store.list_day(self.today), [])
        self.assertEqual(len(self.store.list_day(self.today + timedelta(days=1))), 1)

    def test_weekly_matches_weekday_only(self):
        # 2026-12-27 是星期日；每周日重复
        self.store.add_repeat("周日复盘", "weekly", self.today)
        window = [self.today + timedelta(days=i) for i in range(8)]
        self.assertEqual(self.store.materialize(window), 2)  # 12-27 与 01-03
        self.assertEqual(len(self.store.list_day(date(2027, 1, 3))), 1)
        self.assertEqual(self.store.list_day(date(2026, 12, 28)), [])

    def test_delete_rule_keeps_instances_stops_future(self):
        rule = self.store.add_repeat("喝水打卡", "daily", self.today)
        self.store.materialize(three_days(self.today))
        self.assertTrue(self.store.delete_repeat(rule["id"]))
        self.assertEqual(len(self.store.list_day(self.today)), 1)  # 已生成保留
        later = [self.today + timedelta(days=5)]
        self.assertEqual(self.store.materialize(later), 0)
        # 旧数据兼容：无 _repeats/star 的文件正常加载
        self.assertEqual(TodoStore(self.path).repeats(), [])


class LongTermTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "todos.json"
        self.store = TodoStore(self.path)
        self.today = date(2026, 12, 27)

    def tearDown(self):
        self.tmp.cleanup()

    def test_shortcut_durations_end_inclusive(self):
        for n in (1, 3, 7):
            rule = self.store.add_longterm(f"长期{n}天", self.today, n)
            self.assertEqual(rule["days"], n)
            self.assertEqual(rule["end"],
                             (self.today + timedelta(days=n - 1)).isoformat())
            window = [self.today + timedelta(days=i) for i in range(n + 2)]
            self.store.materialize(window)
            # 起止含头含尾共 n 天，结束日之后不再生成
            got = [d for d in window
                   if any(x.get("repeat_id") == rule["id"]
                          for x in self.store.list_day(d))]
            self.assertEqual(len(got), n)
            self.assertEqual(got[-1], self.today + timedelta(days=n - 1))

    def test_custom_days_clamped_and_invalid(self):
        self.assertEqual(self.store.add_longterm("一年", self.today, 999)["days"], 365)
        self.assertEqual(self.store.add_longterm("至少一天", self.today, 0)["days"], 1)
        self.assertEqual(self.store.add_longterm("字符串天数", self.today, "30")["days"], 30)
        self.assertIsNone(self.store.add_longterm("坏天数", self.today, "abc"))
        self.assertIsNone(self.store.add_longterm("  ", self.today, 7))

    def test_instance_label_fields_and_idempotent(self):
        rule = self.store.add_longterm("每天练字", self.today, 7)
        days = three_days(self.today)
        self.assertEqual(self.store.materialize(days), 2)  # 今日+明日
        self.assertEqual(self.store.materialize(days), 0)  # 幂等
        inst = self.store.list_day(self.today)[0]
        self.assertEqual((inst["longterm_day"], inst["longterm_total"]), (1, 7))
        tomorrow = self.store.list_day(days[2])[0]
        self.assertEqual(tomorrow["longterm_day"], 2)
        self.assertEqual(tomorrow["longterm_end"], rule["end"])

    def test_delete_instance_skips_day_rule_continues(self):
        self.store.add_longterm("晨跑", self.today, 3)
        self.store.materialize(three_days(self.today))
        inst = self.store.list_day(self.today)[0]
        self.store.delete(self.today, inst["id"])
        self.assertEqual(self.store.materialize(three_days(self.today)), 0)
        self.assertEqual(self.store.list_day(self.today), [])
        self.assertEqual(len(self.store.list_day(
            self.today + timedelta(days=1))), 1)  # 明天照常

    def test_carry_longterm_preserves_label_and_merges_target(self):
        rule = self.store.add_longterm("每天拉伸眼皮", self.today, 9)
        days = three_days(self.today)
        self.store.materialize(days)  # 今日第1天 + 明日第2天
        inst = self.store.list_day(self.today)[0]
        moved = self.store.carry(self.today, inst["id"], days[2])
        # 标签保留且序号按目标日重算；明日只剩一条，不与自动实例重复
        self.assertEqual(moved["repeat_id"], rule["id"])
        self.assertEqual((moved["longterm_day"], moved["longterm_total"]),
                         (2, 9))
        tomorrow = self.store.list_day(days[2])
        self.assertEqual(len(tomorrow), 1)
        self.assertEqual(tomorrow[0]["id"], moved["id"])
        self.assertEqual(self.store.list_day(self.today), [])
        # 再次补齐不重复生成（今日已 skipped、明日已有同规则实例）
        self.assertEqual(self.store.materialize(days), 0)
        self.assertEqual(len(self.store.list_day(days[2])), 1)

    def test_advance_longterm_preserves_label_and_merges_target(self):
        rule = self.store.add_longterm("每天拉伸眼皮", self.today, 9)
        days = three_days(self.today)
        self.store.materialize(days)
        tomorrow_inst = self.store.list_day(days[2])[0]
        moved = self.store.carry(days[2], tomorrow_inst["id"], self.today)
        self.assertEqual(moved["repeat_id"], rule["id"])
        self.assertEqual((moved["longterm_day"], moved["longterm_total"]),
                         (1, 9))
        # 今日合并为一条；明日照常补回第2天，不中断长期节奏
        self.assertEqual(len(self.store.list_day(self.today)), 1)
        tomorrow = self.store.list_day(days[2])
        self.assertEqual(len(tomorrow), 1)
        self.assertEqual(tomorrow[0]["longterm_day"], 2)
        self.assertEqual(self.store.materialize(days), 0)

    def test_carry_longterm_from_history_keeps_label(self):
        self.store.add_longterm("晨跑", self.today, 9)
        self.store.materialize(three_days(self.today))
        inst = self.store.list_day(self.today)[0]
        later = self.today + timedelta(days=4)  # 历史顺延到区间内某天
        moved = self.store.carry(self.today, inst["id"], later)
        self.assertEqual((moved["longterm_day"], moved["longterm_total"]),
                         (5, 9))
        self.assertEqual(self.store.materialize([later]), 0)
        self.assertEqual(len(self.store.list_day(later)), 1)

    def test_start_tomorrow_and_legacy_rules_still_work(self):
        tomorrow = self.today + timedelta(days=1)
        self.store.add_longterm("明天开始", tomorrow, 3)
        self.store.add_repeat("旧每天规则", "daily", self.today)
        self.store.materialize(three_days(self.today))
        texts_today = [x["text"] for x in self.store.list_day(self.today)]
        self.assertNotIn("明天开始", texts_today)
        self.assertIn("旧每天规则", texts_today)
        legacy = [x for x in self.store.list_day(self.today)
                  if x["text"] == "旧每天规则"][0]
        self.assertEqual(legacy["repeat_freq"], "daily")


class FocusRecordStoreTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "todos.json"
        self.store = TodoStore(self.path)
        self.today = date(2026, 12, 27)

    def tearDown(self):
        self.tmp.cleanup()

    def test_record_focus_accumulates_and_persists(self):
        self.assertEqual(self.store.focus_of(self.today),
                         {"sessions": 0, "minutes": 0})
        self.store.record_focus(self.today, 25)
        rec = self.store.record_focus(self.today, 7)  # 取消计的整分钟
        self.assertEqual(rec, {"sessions": 2, "minutes": 32})
        reopened = TodoStore(self.path)  # _focus 是 dict，重开不能丢
        self.assertEqual(reopened.focus_of(self.today),
                         {"sessions": 2, "minutes": 32})
        self.assertEqual(reopened.focus_days(), [self.today])

    def test_record_focus_under_one_minute_ignored(self):
        self.store.record_focus(self.today, 0)
        self.assertEqual(self.store.focus_of(self.today)["sessions"], 0)

    def test_focus_coexists_with_todos_and_repeats(self):
        self.store.add(self.today, "写总结")
        self.store.add_longterm("晨跑", self.today, 3)
        self.store.record_focus(self.today, 45)
        reopened = TodoStore(self.path)
        self.assertEqual(len(reopened.list_day(self.today)), 1)
        self.assertEqual(len(reopened.repeats()), 1)
        self.assertEqual(reopened.focus_of(self.today)["minutes"], 45)
        self.assertEqual(reopened.all_days(), [self.today])  # _focus 不算日期桶


class EveningReviewTest(unittest.TestCase):
    def test_hidden_before_2230_visible_after(self):
        from datetime import datetime
        from jinrish.todos import evening_review
        self.assertIsNone(evening_review(datetime(2026, 12, 27, 22, 29), 1, 3))
        self.assertIsNone(evening_review(datetime(2026, 12, 27, 9, 0), 0, 0))
        info = evening_review(datetime(2026, 12, 27, 22, 30), 1, 3)
        self.assertEqual((info["done"], info["total"], info["unfinished"]),
                         (1, 3, 2))
        self.assertIn("完成 1/3", info["text"])
        self.assertNotIn("顺延", info["text"])  # 不催批量顺延，自己决定

    def test_review_all_done_and_empty(self):
        from datetime import datetime
        from jinrish.todos import evening_review
        late = datetime(2026, 12, 27, 23, 5)
        self.assertIn("全部做完", evening_review(late, 3, 3)["text"])
        self.assertIn("没有留下待办", evening_review(late, 0, 0)["text"])


class SleepTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "todos.json"
        self.store = TodoStore(self.path)
        self.today = date(2026, 12, 27)

    def tearDown(self):
        self.tmp.cleanup()
    def test_tier_replies(self):
        from jinrish.todos import SLEEP_TIERS, sleep_label, sleep_reply
        self.assertEqual([k for k, _l, _r in SLEEP_TIERS],
                         ["before22", "22-23", "23-0", "0-1", "after1"])
        self.assertIn("完美作息", sleep_reply("before22"))
        self.assertIn("黄金睡眠", sleep_reply("22-23"))
        self.assertIn("再接再厉", sleep_reply("23-0"))
        self.assertIn("提前半小时", sleep_reply("0-1"))
        self.assertIn("身体要紧", sleep_reply("after1"))
        self.assertEqual(sleep_label("23-0"), "23–0点")
        self.assertIsNone(sleep_reply("nope"))

    def test_record_sleep_persists_and_next_day_resets(self):
        from datetime import timedelta
        self.assertIsNone(self.store.sleep_of(self.today))
        self.assertEqual(self.store.record_sleep(self.today, "23-0"), "23-0")
        self.assertIsNone(self.store.record_sleep(self.today, "bad"))
        reopened = TodoStore(self.path)  # _sleep 是 dict，重开不能丢
        self.assertEqual(reopened.sleep_of(self.today), "23-0")
        self.assertIsNone(reopened.sleep_of(self.today + timedelta(days=1)))
        self.assertEqual(reopened.sleep_days(), [self.today])
        self.assertEqual(reopened.all_days(), [])  # _sleep 不算日期桶


class ThemeTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "todos.json"
        self.store = TodoStore(self.path)

    def tearDown(self):
        self.tmp.cleanup()

    def test_theme_defaults_dark_and_persists(self):
        self.assertEqual(self.store.theme(), "dark")
        self.assertEqual(self.store.set_theme("light"), "light")
        self.assertEqual(TodoStore(self.path).theme(), "light")
        self.assertEqual(self.store.set_theme("bad"), "light")
        self.assertEqual(TodoStore(self.path).theme(), "light")

    def test_palette_contrast(self):
        from jinrish.app import DARK, LIGHT, apply_palette

        def lum(hex_color):
            rgb = [int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
            rgb = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
                   for c in rgb]
            return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]

        def ratio(a, b):
            la, lb = sorted((lum(a), lum(b)), reverse=True)
            return (la + 0.05) / (lb + 0.05)

        self.assertEqual(set(DARK), set(LIGHT))
        for pal in (DARK, LIGHT):
            self.assertGreaterEqual(ratio(pal["INK"], pal["CREAM"]), 7)
            self.assertGreaterEqual(ratio(pal["INK"], pal["CARD"]), 7)
            self.assertGreaterEqual(ratio(pal["MUTED"], pal["CARD"]), 4.5)
            self.assertGreaterEqual(ratio(pal["GOLD"], pal["CARD"]), 3.5)
            self.assertGreaterEqual(ratio(pal["ON_GOLD"], pal["GOLD"]), 3.5)
        self.assertEqual(apply_palette("light"), "light")
        self.assertEqual(apply_palette("nope"), "dark")


class MultilineTest(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "todos.json"
        self.store = TodoStore(self.path)
        from datetime import date
        self.day = date(2026, 12, 28)
        self.next_day = date(2026, 12, 29)

    def tearDown(self):
        self.tmp.cleanup()

    def test_newlines_preserved_and_normalized(self):
        item = self.store.add(self.day, "\n三分化第二天  \r\n背阔肌 4组\n二头弯举 3组\n\n")
        self.assertEqual(item["text"], "三分化第二天\n背阔肌 4组\n二头弯举 3组")
        self.assertEqual(TodoStore(self.path).list_day(self.day)[0]["text"],
                         item["text"])

    def test_edit_and_carry_keep_multiline(self):
        item = self.store.add(self.day, "标题\n细节一")
        self.assertTrue(self.store.edit(self.day, item["id"], "新标题\n细节二\n细节三"))
        moved = self.store.carry(self.day, item["id"], self.next_day)
        self.assertEqual(moved["text"], "新标题\n细节二\n细节三")

    def test_search_matches_detail_line(self):
        self.store.add(self.day, "三分化第二天\n背阔肌 4组")
        hits = self.store.search("背阔肌")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0][1]["text"].split("\n")[0], "三分化第二天")

    def test_wheel_units(self):
        from jinrish.app import wheel_units
        self.assertEqual(wheel_units(-120), 3)   # Windows 向下一格
        self.assertEqual(wheel_units(120), -3)   # 向上
        self.assertEqual(wheel_units(-30), 1)    # 精密触控板小 delta
        self.assertEqual(wheel_units(30), -1)
        self.assertEqual(wheel_units(0, 4), -3)  # Linux Button-4/5
        self.assertEqual(wheel_units(0, 5), 3)
        self.assertEqual(wheel_units(0), 0)

    def test_longterm_multiline_instances(self):
        rule = self.store.add_longterm("拉伸眼皮\n上下左右各10次", self.day, 3)
        self.assertEqual(rule["text"], "拉伸眼皮\n上下左右各10次")
        self.store.materialize([self.day, self.next_day])
        for d in (self.day, self.next_day):
            texts = [x["text"] for x in self.store.list_day(d)]
            self.assertIn("拉伸眼皮\n上下左右各10次", texts)

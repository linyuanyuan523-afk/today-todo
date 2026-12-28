import unittest

from jinrish.focus import FocusTimer


class FocusTimerTest(unittest.TestCase):
    def test_countdown_and_finish_once(self):
        t = FocusTimer(1)
        self.assertEqual(t.mmss, "01:00")
        t.start()
        for _ in range(59):
            self.assertFalse(t.tick())
        self.assertEqual(t.mmss, "00:01")
        self.assertTrue(t.tick())          # 完成只报一次
        self.assertFalse(t.tick())
        self.assertTrue(t.finished)

    def test_pause_keeps_remaining(self):
        t = FocusTimer(25)
        t.start()
        for _ in range(10):
            t.tick()
        t.pause()
        self.assertFalse(t.tick())         # 暂停时不走
        self.assertEqual(t.mmss, "24:50")
        t.toggle()                          # 继续
        t.tick()
        self.assertEqual(t.mmss, "24:49")

    def test_cancel_resets(self):
        t = FocusTimer(15)
        t.start()
        for _ in range(100):
            t.tick()
        t.cancel()
        self.assertEqual(t.mmss, "15:00")
        self.assertFalse(t.running)

    def test_set_minutes_clamps(self):
        t = FocusTimer()
        t.set_minutes(45)
        self.assertEqual(t.mmss, "45:00")
        t.set_minutes(0)
        self.assertEqual(t.mmss, "01:00")


if __name__ == "__main__":
    unittest.main()


class FocusRecordLogicTest(unittest.TestCase):
    def test_elapsed_minutes_cancel_counts_whole_minutes(self):
        from jinrish.focus import encouragement
        t = FocusTimer(25)
        t.start()
        for _ in range(7 * 60 + 30):  # 专注 7 分半后取消
            t.tick()
        self.assertEqual(t.elapsed_minutes, 7)
        t.cancel()
        self.assertEqual(t.elapsed_minutes, 0)  # 重置后不再重复计

    def test_elapsed_under_one_minute_counts_zero(self):
        t = FocusTimer(15)
        t.start()
        for _ in range(59):
            t.tick()
        self.assertEqual(t.elapsed_minutes, 0)

    def test_finished_elapsed_is_full_duration(self):
        t = FocusTimer(1)
        t.start()
        for _ in range(60):
            t.tick()
        self.assertTrue(t.finished)
        self.assertEqual(t.elapsed_minutes, 1)

    def test_encouragement_tiers(self):
        from jinrish.focus import encouragement
        self.assertIn("还没开始", encouragement(0))
        self.assertIn("好头", encouragement(1))
        self.assertIn("好头", encouragement(24))
        self.assertIn("很稳", encouragement(25))
        self.assertIn("很稳", encouragement(59))
        self.assertIn("了不起", encouragement(60))
        self.assertIn("了不起", encouragement(120))
        self.assertIn("活动活动", encouragement(121))

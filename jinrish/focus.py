"""专注计时（番茄钟）纯逻辑：设定时长、开始/暂停/继续/取消、倒计时。

界面每秒调用 tick() 一次；tick 返回 True 表示这一秒刚好专注完成。
专注记录口径：完成整段计设定时长；中途取消/改时长时，已专注的整分钟
（>=1 分钟）也计入当日累计——专注过的时间都算数，标签为「累计专注」。
"""
from __future__ import annotations


class FocusTimer:
    def __init__(self, minutes: int = 25):
        self.duration = max(1, int(minutes)) * 60
        self.remaining = self.duration
        self.running = False
        self.finished = False

    def set_minutes(self, minutes: int) -> None:
        """设定时长并重置（运行中改时长等于重新开始准备）。"""
        self.duration = max(1, min(600, int(minutes))) * 60
        self.remaining = self.duration
        self.running = False
        self.finished = False

    def start(self) -> None:
        if self.finished or self.remaining <= 0:
            self.remaining = self.duration
            self.finished = False
        self.running = True

    def pause(self) -> None:
        self.running = False

    def toggle(self) -> None:
        """开始/暂停/继续三合一。"""
        if self.running:
            self.pause()
        else:
            self.start()

    def cancel(self) -> None:
        """取消：停下并重置回设定时长。"""
        self.running = False
        self.finished = False
        self.remaining = self.duration

    def tick(self, seconds: int = 1) -> bool:
        """走一秒；刚完成时返回 True（只报一次）。"""
        if not self.running:
            return False
        self.remaining -= seconds
        if self.remaining <= 0:
            self.remaining = 0
            self.running = False
            self.finished = True
            return True
        return False

    @property
    def elapsed_seconds(self) -> int:
        """这一段已专注的秒数（完成时等于设定时长）。"""
        return max(0, self.duration - self.remaining)

    @property
    def elapsed_minutes(self) -> int:
        """可计入累计的整分钟数（不足 1 分钟为 0）。"""
        return self.elapsed_seconds // 60

    @property
    def mmss(self) -> str:
        m, s = divmod(self.remaining, 60)
        return f"{m:02d}:{s:02d}"


def encouragement(minutes: int) -> str:
    """按今日累计专注分钟给一句鼓励（温暖、克制）。"""
    m = max(0, int(minutes))
    if m == 0:
        return "还没开始专注，来一小段试试？"
    if m < 25:
        return "开了个好头，继续保持"
    if m < 60:
        return "专注力不错，今天很稳"
    if m <= 120:
        return "深度专注的一天，了不起"
    return "超长专注，记得起来活动活动"

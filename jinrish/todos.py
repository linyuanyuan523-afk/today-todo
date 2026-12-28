"""待办存储（纯本地 JSON）。数据只存在本机，不联网。

结构：{"2026-12-27": [{"id": "...", "text": "...", "done": false,
                        "created": "2026-12-27 14:00:00",
                        "carried_from": "2026-12-26"（可选）,
                        "star": true（可选，标星置顶）,
                        "repeat_id": "..."（可选，长期/重复任务实例）}, ...],
       "_repeats": [{"id": "...", "text": "...", "kind": "longterm",
                     "days": 7, "start": "2026-12-27", "end": "2027-01-02",
                     "skipped": ["2026-12-28"]（删掉的实例日期，不再生成）},
                    旧格式兼容：{"freq": "daily"|"weekly", "weekday": 0-6,
                     "start": ...}（早期每天/每周重复规则，仍可读）]}
按日期分桶：昨日/今日/明日三栏直接读对应日期那一桶，
跨天不用搬数据——昨天的未完成自然留在昨日栏，可一键顺延到今日。
长期任务：设为长期 N 天（1-365），从起始日（含）起每天出现，至结束日（含）止。
规则与待办同存一个 JSON 的 "_repeats" 键（旧数据无此键，自动兼容）；
启动/跨天时 materialize() 把昨日/今日/明日该出现的实例补齐，幂等不重复。
专注记录同存 "_focus" 键：{"2026-12-27": {"sessions": 2, "minutes": 50}}，
完成整段计设定时长，中途取消计已专注的整分钟（>=1 分钟才计一次）。
主题选择同存 "_theme" 键："dark"（默认）或 "light"，下次打开保持。
睡眠互动同存 "_sleep" 键：{"2026-12-27": "23-0"}，记的是回答当天
（昨晚几点睡的），同一天显示已选与回复，次日重新提问；只温和提醒，不责备。
未来计划：指定日期的计划直接存进那一天的待办桶并带 "future": true 标记，
到日子自然出现在明日/今日栏；未来计划列表汇总所有带标记的条目，
过期未完成的也列出提醒，不重复生成、不另存一份数据。
"""
from __future__ import annotations

import json
import os
import uuid
from datetime import date, datetime, time, timedelta
from pathlib import Path


def normalize_text(text: str) -> str:
    """多行待办规范化：统一换行、去每行尾空格、去首尾空行，保留中间细节行。"""
    lines = [ln.rstrip() for ln in str(text).replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    return "\n".join(lines).strip()


def three_days(today: date | None = None) -> tuple[date, date, date]:
    """(昨日, 今日, 明日)。"""
    t = today or date.today()
    return t - timedelta(days=1), t, t + timedelta(days=1)


class TodoStore:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.data: dict[str, list[dict]] = self._load()

    def _load(self) -> dict:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                data = {str(k): [dict(x) for x in v if isinstance(x, dict)]
                        for k, v in raw.items() if isinstance(v, list)}
                sleep = raw.get("_sleep")
                if isinstance(sleep, dict):  # 睡眠记录是 dict，不是 list
                    data["_sleep"] = {str(k): v for k, v in sleep.items()
                                      if v in SLEEP_TIER_KEYS}
                if raw.get("_theme") in ("dark", "light"):
                    data["_theme"] = raw["_theme"]
                focus = raw.get("_focus")
                if isinstance(focus, dict):  # 专注记录是 dict，不是 list
                    data["_focus"] = {
                        str(k): {"sessions": int(v.get("sessions", 0)),
                                 "minutes": int(v.get("minutes", 0))}
                        for k, v in focus.items() if isinstance(v, dict)}
                return data
        except (OSError, ValueError, TypeError):
            pass
        return {}

    def _save(self) -> None:
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1),
                       encoding="utf-8")
        os.replace(tmp, self.path)

    @staticmethod
    def _key(day: date) -> str:
        return day.isoformat()

    def list_day(self, day: date) -> list[dict]:
        # 标星置顶：星标在前，其余保持创建顺序（sorted 稳定）
        items = list(self.data.get(self._key(day), []))
        return sorted(items, key=lambda x: not x.get("star"))

    def counts(self, day: date) -> tuple[int, int]:
        items = self.list_day(day)
        return sum(1 for x in items if x.get("done")), len(items)

    def add(self, day: date, text: str, future: bool = False) -> dict | None:
        text = normalize_text(text)
        if not text:
            return None
        item = {"id": uuid.uuid4().hex[:12], "text": text, "done": False,
                "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        if future:
            item["future"] = True
        self.data.setdefault(self._key(day), []).append(item)
        self._save()
        return item

    # ---- 未来计划（指定日期，到那天自然显示）----
    def add_future(self, day: date, text: str,
                   today: date | None = None) -> dict | None:
        """把计划放到指定日期（须晚于今天）。存入那天的桶，带 future 标记。"""
        if day <= (today or date.today()):
            return None
        return self.add(day, text, future=True)

    def future_plans(self, today: date | None = None) -> list[tuple[date, dict]]:
        """所有未来计划（带 future 标记），按日期升序、标星优先。

        含已到期/过期的未完成计划（列表里高亮提醒）；已完成且已过期的
        不再列出，避免列表越积越长。数据本身仍留在对应日期桶里。
        """
        t = today or date.today()
        out = []
        for day in sorted(self.all_days()):
            for item in self.list_day(day):
                if not item.get("future"):
                    continue
                if day < t and item.get("done"):
                    continue
                out.append((day, item))
        return out

    @staticmethod
    def days_until(day: date, today: date | None = None) -> int:
        """还有几天：0=今天，1=明天，负数=已过期几天。"""
        return (day - (today or date.today())).days

    def reschedule(self, from_day: date, item_id: str,
                   to_day: date) -> dict | None:
        """把一条待办改到另一个日期（保留 id/星标/标记，不重复生成）。"""
        item = self._find(from_day, item_id)
        if item is None:
            return None
        if to_day == from_day:
            return item
        src = self.data.get(self._key(from_day), [])
        kept = [x for x in src if x.get("id") != item_id]
        if kept:
            self.data[self._key(from_day)] = kept
        else:
            self.data.pop(self._key(from_day), None)
        # 目标日已有同一条（同 id）时不重复放
        bucket = self.data.setdefault(self._key(to_day), [])
        if not any(x.get("id") == item_id for x in bucket):
            bucket.append(item)
        self._save()
        return item

    def _find(self, day: date, item_id: str) -> dict | None:
        for x in self.data.get(self._key(day), []):
            if x.get("id") == item_id:
                return x
        return None

    def toggle(self, day: date, item_id: str) -> bool:
        item = self._find(day, item_id)
        if item is None:
            return False
        item["done"] = not item.get("done", False)
        self._save()
        return True

    def toggle_star(self, day: date, item_id: str) -> bool:
        item = self._find(day, item_id)
        if item is None:
            return False
        if item.get("star"):
            item.pop("star", None)
        else:
            item["star"] = True
        self._save()
        return True

    def edit(self, day: date, item_id: str, text: str) -> bool:
        text = normalize_text(text)
        item = self._find(day, item_id)
        if item is None or not text:
            return False
        item["text"] = text
        self._save()
        return True

    def delete(self, day: date, item_id: str) -> bool:
        victim = self._find(day, item_id)
        if victim is not None and victim.get("repeat_id"):
            # 删掉的重复实例记入规则 skipped，之后不再自动生成那一天
            self._skip_repeat(victim["repeat_id"], day)
        items = self.data.get(self._key(day), [])
        kept = [x for x in items if x.get("id") != item_id]
        if len(kept) == len(items):
            return False
        if kept:
            self.data[self._key(day)] = kept
        else:
            self.data.pop(self._key(day), None)
        self._save()
        return True

    def carry(self, from_day: date, item_id: str, to_day: date) -> dict | None:
        """把某天未完成的待办顺延/提前到另一天（原条目移除，标记来源）。

        长期/重复实例移动时保留 repeat 元数据，标签（长期·第X/N天）不丢；
        长期天数序号按目标日期重算（目标日在规则区间内时），区间外保留原序号。
        目标日已有同规则未完成实例时合并为一条，不出现两条一样的。
        顺延（往后挪）后原日期记入 skipped，不再补生成；
        提前（往前挪）则原日期照常补生成那一天的实例，不中断长期节奏。
        """
        found = self._find(from_day, item_id)
        if found is None or found.get("done"):
            return None
        item = dict(found)
        # 移除原条目（不走 delete：是否 skipped 取决于移动方向，见上）
        src = self.data.get(self._key(from_day), [])
        kept = [x for x in src if x.get("id") != item_id]
        if kept:
            self.data[self._key(from_day)] = kept
        else:
            self.data.pop(self._key(from_day), None)
        moved = {"id": uuid.uuid4().hex[:12], "text": item["text"],
                 "done": False,
                 "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                 "carried_from": self._key(from_day)}
        if item.get("star"):
            moved["star"] = True
        if item.get("future"):
            moved["future"] = True
        rid = item.get("repeat_id")
        if rid:
            for k in ("repeat_id", "repeat_kind", "longterm_day",
                      "longterm_total", "longterm_end", "repeat_freq"):
                if k in item:
                    moved[k] = item[k]
            rule = next((r for r in self.repeats()
                         if r.get("id") == rid), None)
            if rule is not None and (rule.get("kind") == "longterm"
                                     or rule.get("end")):
                try:
                    start = date.fromisoformat(rule.get("start", ""))
                    end = date.fromisoformat(rule.get("end", ""))
                except ValueError:
                    start = end = None
                if start is not None and start <= to_day <= end:
                    moved["repeat_kind"] = "longterm"
                    moved["longterm_day"] = (to_day - start).days + 1
                    moved["longterm_total"] = rule.get("days") or (
                        end - start).days + 1
                    moved["longterm_end"] = rule.get("end", "")
            if to_day > from_day:
                self._skip_repeat(rid, from_day)
            # 目标日同规则未完成实例合并掉，只留移动过来的这一条
            bucket = self.data.setdefault(self._key(to_day), [])
            dupes = [x for x in bucket
                     if x.get("repeat_id") == rid and not x.get("done")]
            if dupes:
                if any(x.get("star") for x in dupes):
                    moved["star"] = True
                dupe_ids = {x.get("id") for x in dupes}
                bucket = [x for x in bucket
                          if x.get("id") not in dupe_ids]
                self.data[self._key(to_day)] = bucket
            bucket.append(moved)
            self._save()
            if to_day < from_day:
                # 提前后原日期仍应有那一天的实例，立即补齐
                self.materialize([from_day])
            return moved
        self.data.setdefault(self._key(to_day), []).append(moved)
        self._save()
        return moved

    # ---- 主题（深色/浅色）----
    def theme(self) -> str:
        return self.data.get("_theme") if self.data.get("_theme") in (
            "dark", "light") else "dark"

    def set_theme(self, name: str) -> str:
        if name not in ("dark", "light"):
            return self.theme()
        self.data["_theme"] = name
        self._save()
        return name

    # ---- 专注记录 ----
    def focus_of(self, day: date) -> dict:
        rec = self.data.get("_focus", {}).get(self._key(day), {})
        return {"sessions": int(rec.get("sessions", 0)),
                "minutes": int(rec.get("minutes", 0))}

    def record_focus(self, day: date, minutes) -> dict:
        """记一次专注：minutes 为整分钟，<1 不记。返回当日累计。"""
        try:
            m = int(minutes)
        except (TypeError, ValueError):
            m = 0
        if m < 1:
            return self.focus_of(day)
        rec = self.data.setdefault("_focus", {}).setdefault(
            self._key(day), {"sessions": 0, "minutes": 0})
        rec["sessions"] = int(rec.get("sessions", 0)) + 1
        rec["minutes"] = int(rec.get("minutes", 0)) + m
        self._save()
        return self.focus_of(day)

    def focus_days(self) -> list[date]:
        days = []
        for k in self.data.get("_focus", {}):
            try:
                days.append(date.fromisoformat(k))
            except ValueError:
                continue
        return sorted(days, reverse=True)

    # ---- 睡眠互动（你昨晚几点睡的）----
    def sleep_of(self, day: date) -> str | None:
        tier = self.data.get("_sleep", {}).get(self._key(day))
        return tier if tier in SLEEP_TIER_KEYS else None

    def record_sleep(self, day: date, tier: str) -> str | None:
        """记录回答当天昨晚的入睡档位；非法档位不记。返回档位。"""
        if tier not in SLEEP_TIER_KEYS:
            return None
        self.data.setdefault("_sleep", {})[self._key(day)] = tier
        self._save()
        return tier

    def sleep_days(self) -> list[date]:
        days = []
        for k in self.data.get("_sleep", {}):
            try:
                days.append(date.fromisoformat(k))
            except ValueError:
                continue
        return sorted(days, reverse=True)

    # ---- 长期任务（兼容旧重复规则）----
    @staticmethod
    def clamp_days(days) -> int | None:
        """长期天数钳制到 1-365；非数字返回 None。"""
        try:
            n = int(days)
        except (TypeError, ValueError):
            return None
        return max(1, min(365, n))

    def repeats(self) -> list[dict]:
        return list(self.data.get("_repeats", []))

    def add_repeat(self, text: str, freq: str, start: date) -> dict | None:
        """新建重复规则（daily 每天 / weekly 每周同星期几），从 start 起生效。"""
        text = normalize_text(text)
        if not text or freq not in ("daily", "weekly"):
            return None
        rule = {"id": uuid.uuid4().hex[:12], "text": text, "freq": freq,
                "weekday": start.weekday(), "start": self._key(start),
                "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "skipped": []}
        self.data.setdefault("_repeats", []).append(rule)
        self._save()
        return rule

    def add_longterm(self, text: str, start: date, days) -> dict | None:
        """新建长期任务：从 start（含）起每天出现，共 days 天（1-365）。"""
        text = normalize_text(text)
        n = self.clamp_days(days)
        if not text or n is None:
            return None
        rule = {"id": uuid.uuid4().hex[:12], "text": text,
                "kind": "longterm", "days": n,
                "start": self._key(start),
                "end": self._key(start + timedelta(days=n - 1)),
                "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "skipped": []}
        self.data.setdefault("_repeats", []).append(rule)
        self._save()
        return rule

    def delete_repeat(self, rule_id: str) -> bool:
        """删规则：以后不再生成；已生成的实例保留，可单独删除。"""
        rules = self.data.get("_repeats", [])
        kept = [r for r in rules if r.get("id") != rule_id]
        if len(kept) == len(rules):
            return False
        if kept:
            self.data["_repeats"] = kept
        else:
            self.data.pop("_repeats", None)
        self._save()
        return True

    def _skip_repeat(self, rule_id: str, day: date) -> None:
        for rule in self.data.get("_repeats", []):
            if rule.get("id") == rule_id:
                skipped = rule.setdefault("skipped", [])
                if self._key(day) not in skipped:
                    skipped.append(self._key(day))

    @staticmethod
    def _rule_due(rule: dict, day: date) -> bool:
        try:
            start = date.fromisoformat(rule.get("start", ""))
        except ValueError:
            return False
        if day < start or day.isoformat() in rule.get("skipped", []):
            return False
        if rule.get("kind") == "longterm" or rule.get("end"):
            try:
                return day <= date.fromisoformat(rule.get("end", ""))
            except ValueError:
                return False
        if rule.get("freq") == "daily":
            return True
        if rule.get("freq") == "weekly":
            return day.weekday() == rule.get("weekday")
        return False

    def materialize(self, days) -> int:
        """把 days 里该出现的重复实例补齐（幂等：同规则同日只生成一条）。"""
        created = 0
        for rule in self.repeats():
            for day in days:
                if not self._rule_due(rule, day):
                    continue
                bucket = self.data.setdefault(self._key(day), [])
                if any(x.get("repeat_id") == rule["id"] for x in bucket):
                    continue
                inst = {"id": uuid.uuid4().hex[:12], "text": rule["text"],
                        "done": False,
                        "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "repeat_id": rule["id"]}
                if rule.get("kind") == "longterm" or rule.get("end"):
                    start = date.fromisoformat(rule["start"])
                    inst["repeat_kind"] = "longterm"
                    inst["longterm_day"] = (day - start).days + 1
                    inst["longterm_total"] = rule.get("days") or (
                        date.fromisoformat(rule["end"]) - start).days + 1
                    inst["longterm_end"] = rule.get("end", "")
                else:  # 旧每天/每周规则
                    inst["repeat_freq"] = rule.get("freq", "daily")
                bucket.append(inst)
                created += 1
        if created:
            self._save()
        return created

    def all_days(self) -> list[date]:
        """所有有记录的日期，倒序（新到旧）。旧数据永不自动删除。"""
        days = []
        for k in self.data:
            try:
                days.append(date.fromisoformat(k))
            except ValueError:
                continue
        return sorted(days, reverse=True)

    def search(self, query: str) -> list[tuple[date, dict]]:
        q = query.strip().lower()
        out = []
        for day in self.all_days():
            for item in self.list_day(day):
                if not q or q in item.get("text", "").lower():
                    out.append((day, item))
        return out


REVIEW_TIME = time(22, 30)  # 晚间复盘出现时间（本地时间）


def evening_review(now: datetime, done: int, total: int) -> dict | None:
    """22:30 后返回晚间复盘信息，否则 None（now 可注入便于测试）。"""
    if now.time() < REVIEW_TIME:
        return None
    unfinished = max(0, total - done)
    if total == 0:
        text = "🌙 晚间复盘：今日没有留下待办，安心休息"
    elif unfinished == 0:
        text = f"🌙 晚间复盘：今日完成 {done}/{total}，全部做完，早点休息"
    else:
        # 不提供批量顺延：明天在昨日栏逐条决定顺不顺延
        text = (f"🌙 晚间复盘：今日完成 {done}/{total}，"
                f"还有 {unfinished} 件没做完，明天再看也来得及，先休息吧")
    return {"done": done, "total": total, "unfinished": unfinished,
            "text": text}


# 睡眠档位：(key, 按钮文字, 温和回复)。依据成人 7-9 小时、尽量早睡的
# 一般建议；目标 23:30 收尾、0 点前躺好。只鼓励，不责备。
SLEEP_TIERS = [
    ("before22", "22点前", "完美作息，身体会谢谢你"),
    ("22-23", "22–23点", "非常棒，黄金睡眠时间"),
    ("23-0", "23–0点", "还蛮早，再接再厉，往23点半靠一靠"),
    ("0-1", "0–1点", "有点晚了，今晚试着提前半小时"),
    ("after1", "1点后", "太晚啦，今晚早点收尾，身体要紧"),
]
SLEEP_TIER_KEYS = {k for k, _label, _reply in SLEEP_TIERS}


def sleep_reply(tier: str) -> str | None:
    """档位对应的温和回复；非法档位返回 None。"""
    for key, _label, reply in SLEEP_TIERS:
        if key == tier:
            return reply
    return None


def sleep_label(tier: str) -> str | None:
    for key, label, _reply in SLEEP_TIERS:
        if key == tier:
            return label
    return None

#!/usr/bin/env python3
"""Read/write 今日事待办板 todos.json (local file).

Path resolution: $JINRISH_TODOS, else %APPDATA%/JinrishTodo/todos.json
(legacy %APPDATA%/OrderHelper fallback), else ~/.jinrish-todo/todos.json.
Usage: todo.py list [date] | add <date> <text> | done <date> <id-or-text> | carry <from> <to> <id-or-text>
Dates: today/yesterday/tomorrow or YYYY-MM-DD (local time)."""
import json, os, sys, uuid
from datetime import date, datetime, timedelta
from pathlib import Path

def todos_path() -> Path:
    env = os.environ.get("JINRISH_TODOS")
    if env:
        return Path(env)
    if os.name == "nt":
        appdata = Path(os.environ.get("APPDATA", Path.home()))
        new, legacy = appdata / "JinrishTodo" / "todos.json", appdata / "OrderHelper" / "todos.json"
        return legacy if not new.exists() and legacy.exists() else new
    return Path.home() / ".jinrish-todo" / "todos.json"

def resolve(d):
    t = date.today()
    return {"today": t, "yesterday": t - timedelta(days=1), "tomorrow": t + timedelta(days=1)}.get(d) or date.fromisoformat(d)

def load():
    p = todos_path()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

def save(data):
    p = todos_path(); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

def find(items, key):
    for it in items:
        if it["id"] == key or key in it["text"]:
            return it
    raise SystemExit(f"not found: {key}")

def main():
    a = sys.argv[1:]
    if not a or a[0] == "list":
        data = load()
        days = [resolve(a[1])] if len(a) > 1 else [date.today() + timedelta(days=n) for n in (-1, 0, 1)]
        for d in days:
            items = data.get(d.isoformat(), [])
            print(f"{d} ({sum(i['done'] for i in items)}/{len(items)})")
            for i in items:
                print(f"  {'[x]' if i['done'] else '[ ]'} {i['text']}  ({i['id']})")
    elif a[0] == "add":
        d = resolve(a[1]).isoformat(); data = load()
        item = {"id": uuid.uuid4().hex[:12], "text": " ".join(a[2:]), "done": False,
                "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        data.setdefault(d, []).append(item); save(data); print(f"added to {d}: {item['text']} ({item['id']})")
    elif a[0] == "done":
        d = resolve(a[1]).isoformat(); data = load(); it = find(data.get(d, []), a[2])
        it["done"] = True; save(data); print(f"done: {it['text']}")
    elif a[0] == "carry":
        src, dst = resolve(a[1]).isoformat(), resolve(a[2]).isoformat(); data = load()
        it = find(data.get(src, []), a[3]); data[src].remove(it); it["carried_from"] = src
        data.setdefault(dst, []).append(it); save(data); print(f"carried {src}->{dst}: {it['text']}")
    else:
        raise SystemExit(__doc__)

if __name__ == "__main__":
    main()

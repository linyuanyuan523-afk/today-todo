---
name: jinrish-todo
description: Read and update the user's 今日事待办板 desktop todo board (yesterday/today/tomorrow, carry-over, history). Use when the user asks what's on their todo board, or to add/check/carry a todo.
---

# 今日事待办板

Data is a local JSON file (see script for path resolution; override with `JINRISH_TODOS`).

- `python3 scripts/todo.py list` — yesterday/today/tomorrow
- `python3 scripts/todo.py add today 买牛奶` — date: today/yesterday/tomorrow/YYYY-MM-DD
- `python3 scripts/todo.py done today <id或文字片段>`
- `python3 scripts/todo.py carry yesterday today <id或文字片段>`

Only add/check/carry when the user asks or clearly agrees; report what changed. Never delete history.

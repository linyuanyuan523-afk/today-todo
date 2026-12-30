# 给 AI 助手的使用说明

今日事 · 待办板的数据是纯本地 JSON，任何能运行 Python、能读写本地文件的 AI 助手（或你自己写的脚本）都可以帮主人读写待办，不需要联网、不需要账号。

## 数据文件

- Windows：`%APPDATA%\JinrishTodo\todos.json`（旧版路径 `%APPDATA%\OrderHelper\todos.json` 会自动兼容）
- macOS / Linux：`~/.jinrish-todo/todos.json`
- 自定义位置：设置环境变量 `JINRISH_TODOS` 指向你的 todos.json

格式是按日期分桶的 JSON，键是 `YYYY-MM-DD`，值是当天待办数组：

```json
{
  "2026-12-30": [
    {"id": "a7d825ac6c0a", "text": "提交报告", "done": false, "created": "2026-12-30 09:00:00"}
  ]
}
```

条目字段：`id`（唯一标识）、`text`（内容，可多行）、`done`（是否完成）、`created`（创建时间）；可选 `star`（标星）、`carried_from`（顺延来源日期）、`repeat`（长期规则）、`future`（未来计划标记）。桌面应用打开时读一次文件，AI 改完后，主人重新打开或刷新应用即可看到。

## 用现成脚本读写（推荐）

仓库里自带 `skill/jinrish-todo/scripts/todo.py`，零第三方依赖：

```bash
python3 skill/jinrish-todo/scripts/todo.py list                 # 昨日/今日/明日
python3 skill/jinrish-todo/scripts/todo.py add tomorrow 买牛奶   # 日期可用 today/yesterday/tomorrow/YYYY-MM-DD
python3 skill/jinrish-todo/scripts/todo.py done today 买牛奶     # 按 id 或文字片段匹配
python3 skill/jinrish-todo/scripts/todo.py carry yesterday today 买牛奶  # 逐条顺延
```

## 把 skill 装到你的 AI 助手里

`skill/jinrish-todo/` 是一个标准 skill 文件夹（含 `SKILL.md` 和脚本）：

- 支持 skill 的助手：把整个 `jinrish-todo` 文件夹复制到助手的 skills 目录即可，`SKILL.md` 已写明触发条件和规则。
- 不支持 skill 的助手：把本文件发给它，让它按上面的命令调用脚本；或让它直接读写 todos.json（改前先备份，改后保持 JSON 合法）。

## AI 操作规则（请遵守）

1. **只在主人要求或明确同意时**添加、勾选、顺延；改完要告诉主人改了什么。
2. **永不删除历史**：过去日期的待办只读回看，不清理、不覆盖。
3. **逐条顺延**：未完成项是否顺延由主人决定，不要批量自动顺延。
4. 不替主人决定优先级之外的事：不要擅自改期、改文字或标星，除非主人要求。
5. 文件不存在或读不到就如实说，不要编造待办内容。

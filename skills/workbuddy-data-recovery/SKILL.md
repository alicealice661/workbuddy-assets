---
name: workbuddy-data-recovery
description: 恢复 WorkBuddy 中误删的任务（会话）或自动化，或直接查询/修改 WorkBuddy 自身数据层。当用户说「恢复已删除的任务」「那个任务删了还能找回吗」「自动化不见了」「左侧任务列表少了」时使用。核心事实：workbuddy.db 的 sessions / automations 表都是**软删除**，数据从未真正丢失。
agent_created: true
---

# WorkBuddy 任务 / 自动化恢复

## 核心结论（先记住）

WorkBuddy 的**任务（会话）和自动化都是软删除**：

- 主库 `~/.workbuddy/workbuddy.db`（SQLite，WAL 模式）
- `sessions` 表 = 客户端左侧「任务(N)」列表
- `automations` 表 = 自动化（定时任务）
- 两表都有 `deleted_at` 列。**删除只是往这列打一个毫秒时间戳，整行数据原样保留**
- 会话正文另存于 `~/.workbuddy/projects/<cwd转横线>/<sessionId>.jsonl`，**删除时不会删正文**

→ 所以「删掉的任务」在数据层 100% 可恢复，不需要任何外部工具。

## 标准流程

### 1. 备份基线（必做，零风险）

```bash
cd ~/.workbuddy
B="backups/workbuddy.db.preundo-$(date +%Y%m%d-%H%M%S)"
mkdir -p backups
cp workbuddy.db "$B.db"; cp workbuddy.db-wal "$B.db-wal"; cp workbuddy.db-shm "$B.db-shm"
```

> ⚠️ **必须连 `-wal` 一起复制**，否则读不到最近写入（WAL 可能有好几 MB 未 checkpoint）。

### 2. 列举被删条目

用 Python（`sqlite3` 内置，无需装包）：

```python
import sqlite3, datetime
db = r"~\.workbuddy\workbuddy.db"
con = sqlite3.connect(db, timeout=20); con.row_factory = sqlite3.Row
for r in con.execute("""select id,title,custom_title,deleted_at,cwd,is_background_automation
                        from sessions where deleted_at is not null
                        order by deleted_at desc"""):
    print(r["id"], r["custom_title"] or r["title"], r["deleted_at"])
```

自动化同理：`select id,name,status,deleted_at from automations`（注意 status 可能仍显示 ACTIVE，别被误导）。

### 3. 执行恢复

```sql
UPDATE sessions SET deleted_at=NULL WHERE id='<sessionId>';
-- 自动化：UPDATE automations SET deleted_at=NULL WHERE id='<automationId>';
```

**只改 `deleted_at`，不要动 `updated_at` / `last_activity_at`**，否则任务会被顶到列表最前、打乱原有时间排序。

### 4. 验证

- 复查该行 `deleted_at` 是否为 None，`select count(*) ... where deleted_at is null` 是否 +1
- 确认正文存在：`wc -l ~/.workbuddy/projects/<cwd转横线>/<id>.jsonl`

### 5. 生效

**必须重启 WorkBuddy 客户端**，左侧任务列表才会重新加载显示。改库时客户端在运行是允许的（WAL 支持并发），但重启前 UI 不会刷新。

## 正向场景：主动删除任务 / 自动化（没有原生工具，只能改库）

老大说「删掉这个任务」「把这个任务去掉」时，客户端没有可调用的删除接口，做法与恢复完全对称——**同样是只写 `deleted_at`**：

1. **先备份**（同第 1 步）。
2. **定位目标会话**。当前会话的 `cwd` 就是本次工作目录，用 `like` 匹配尾段最稳：

   ```sql
   select id,title,custom_title,cwd,deleted_at from sessions
   where cwd like '%<目录尾段，如 2026-10-13-10-34-19>'
   order by created_at desc;
   ```

   ⚠️ **坑：用 `cwd = r'C:\...\2026-10-13-10-34-19'` 精确匹配会查不到行**（返回 None → `TypeError: 'NoneType' object is not subscriptable`）。改用 `like '%尾段'`。定位到后要打印 `title` 让老大确认是哪一条。

3. **删除**（幂等，避免误覆盖已有时间戳）：

   ```sql
   UPDATE sessions SET deleted_at = <毫秒时间戳>
   WHERE id = '<sessionId>' AND deleted_at IS NULL;
   ```

   同样**不动** `updated_at` / `last_activity_at`。

4. **验证**：`rows_updated = 1`；`deleted_at` 由 None 变为时间戳；`select count(*) ... where deleted_at is null` 少 1。
5. **抗回写复核**：写完后 `sleep 20` 再查一次 `deleted_at`。仍非空 = 客户端没有把行回写复活。**注意**：客户端可能在本轮回复结束时才持久化会话，所以仍要提醒老大「重启客户端后若该任务还在，再喊我删一次」。
6. **生效**：同样需重启客户端。正文 jsonl 不删，随时可恢复。

> 只删任务时**不要顺手删交付文件**（桌面报告、发布目录等）。文件是否清理要单独问。

## 关键路径速查

| 用途 | 路径 |
|---|---|
| 主库 | `~/.workbuddy/workbuddy.db`（+`-wal` / `-shm`） |
| 任务列表 | 表 `sessions`（字段 `deleted_at`） |
| 自动化 | 表 `automations`（字段 `deleted_at`） |
| 自动化运行历史 | 表 `automation_runs` / `automation_runtime_state`，日志 `~/.workbuddy/logs/automation.log` |
| 会话正文 | `~/.workbuddy/projects/<cwd转横线>/<sessionId>.jsonl` |
| 改自动化前的旧版快照 | `~/.workbuddy/automation-backups/*.json` |
| 我的备份目录 | `~/.workbuddy/backups/` |

## 坑与注意事项

- **不要**用 `sqlite3` CLI 假设存在；直接用 Python 标准库，本机 `~\.workbuddy\binaries\python\versions\3.13.12\python.exe` 可用。中文输出加 `PYTHONIOENCODING=utf-8`。
- 查库时**先复制一份再查**也可（`cp workbuddy.db* /tmp/probe/`），避免误写；但恢复动作必须写在原库。
- 若报 `database is locked`：说明客户端写入繁忙，`timeout` 调大重试，或让用户临时退出客户端。
- 恢复后如果列表里仍不出现，检查是否有 edge-sync 同步覆盖（`~/.workbuddy/logs/*/edge-sync.log`）。

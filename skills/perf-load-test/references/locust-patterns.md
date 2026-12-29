# locust 写法与踩坑（配合 gen_locust.py 生成的 locustfile.py）

生成器已覆盖 90% 场景（登录态、权重、状态码/字段断言）。要超出模板的能力，看这页。

## 1. 登录态的三种常见形态

| 形态 | 场景写法 |
|---|---|
| 返回体直接是 `{"token": "xxx"}` | `token_json_path: "token"` |
| 包了一层 `{"data": {"token": ...}}` | `token_json_path: "data.token"`（`_dig` 支持多级与数组下标 `data.list.0.id`） |
| 前缀型 Header（JWT） | `header: "Authorization", header_prefix: "Bearer "` |

**验证登录态是否带上**：冒烟（1 用户）阶段看错误率；如果全是 401/302，先用 curl 复现登录，确认返回体结构再改配置。

## 2. 参数化（别让所有人查同一条数据）

生成文件里 `_call` 是通用方法，需要参数池时在 locustfile.py 末尾追加：

```python
import csv, random
IDS = [r[0] for r in csv.reader(open("ids.csv"))][1:]

# 然后覆盖某个接口的调用（编号对应 endpoints 顺序）
def _call_1(self):
    ep = CFG["endpoints"][1]
    with self.client.get(ep["path"].replace("{id}", random.choice(IDS)),
                         catch_response=True, name=ep["name"]) as r:
        ...
```

要点：
- **name 固定**（`name=ep["name"]`），否则每个 id 在统计里成一行，报告没法看。
- 参数池别只放一条：并发下全是同一条数据，缓存命中率虚高，QPS 虚高。

## 3. 断言的正确姿势

- 状态码断言：`expect_status` 支持列表（如 `[200, 201]`）。
- 业务断言：`expect_json_key` 只做"字段存在"检查；要校验值时用 catch_response 自己写。
- **警惕"假成功"**：很多系统 HTTP 200 但 body 里 `code: 500`。把 `expect_json_key: "code"` 加上，再配合下面的值校验：

```python
body = r.json()
if isinstance(body, dict) and str(body.get("code")) not in ("0", "200", "success"):
    r.failure("业务码 %s" % body.get("code"))
```

## 4. 多进程（客户端先成为瓶颈时）

单进程 locust 大约几千 RPS 就到顶（gevent + 单核）。QPS 上不去、locust 进程 CPU 100% 时：

```bash
python run_load.py --dir ./perf-run --processes 4
```

前提：先确认**服务端**没打满（看服务端 CPU/慢日志），否则加客户端没用。

## 5. 时间参数

- `spawn_rate` 别太大：1 秒拉满 200 用户，等于瞬间打一波尖峰，P95 全是垃圾数据。经验值 ≤ 10/s。
- 每级时长 ≥ 30s：前几秒都在 ramp-up，太短统计失真；找稳态至少留 20s 平台期。
- Windows 上时长用 `"30s"` `"1m"` `"2m30s"` 这类字符串。

## 6. 常见坑速查

| 坑 | 现象 | 处理 |
|---|---|---|
| Git Bash 吃掉 `/` 开头参数 | `--pick /sk-oms-...` 变成 Git 安装路径 | `--pick sk-oms-...`（生成器已做兜底归一） |
| locust 统计文件找不到 | 脚本报"没生成统计文件" | 看 `runs/stage<N>.log`；文件名可能是 `stage<N>.json` 或 `.json.json`（run_load 已兼容两者） |
| 全部请求 401 | 登录失败/token 字段路径错 | 先 curl 登录接口核对返回结构 |
| 100% ConnectionError 且秒回 | 目标端口不通/网关拒绝 | curl 确认连通性 |
| ConnectionError 大量但延迟高 | 服务端连接数打满 | 降 spawn_rate，查服务端连接池/TIME_WAIT |
| 统计里同一接口几千行 | name 里带了变量 | 参数化时固定 `name=` |
| 压测机器时间不同步 | 分布式时统计错乱 | 用 `--processes` 单机多进程，先不上分布式 |

## 7. locust 自带能力速查

```bash
python -m locust -f locustfile.py --headless \
  -u 20 -r 2 -t 1m --host http://x \
  --only-summary          # 不刷中间过程
  --exit-code-on-error 0  # 有失败也不非零退出（run_load 自己判）
  --json-file stage1      # 最终统计 -> stage1.json
  --csv stage1            # stage1_stats.csv / _failures.csv / _stats_history.csv
  --processes 4           # 多进程
  --html r.html           # locust 自带报告（判据弱，最终报告用 make_report.py）
```

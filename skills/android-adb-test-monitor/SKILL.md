---
name: android-adb-test-monitor
description: 内网 Android 终端（RK3568/晨检仪/称重/人脸识别/留样柜等）的 adb 接入、多路监测（日志/触控/网络/页面）、测试后取证、复测报告与用例回填。做设备功能测试、复测、抓现场证据、出报告、更新用例时使用。
version: 2.0.0
updated: 2026-11-16
agent_created: true
---

# Android 终端 adb 监测与复测报告

面向「人工操作设备 + Agent 侧实时采集 + 事后取证出报告」的场景。

| 已验证基线 | 值 |
|---|---|
| 设备 | RK3568 / RK3566 一体机：智慧食堂终端、晨检仪、称重/出入库终端、掌部识别 APK |
| 系统 | Android 11（**无 root 为常态**，fd / 串口计数器读不到） |
| 应用版本 | 晨检仪 V10.11.002、信联PDA V11.11.001 等 |
| 主机 | Windows 11 + Git Bash；adb 37.0.0（`D:\adb\platform-tools`） |

> **本文件是索引，不是全集。** 按下面这张表定位，只加载需要的那一份 references，别一次全读。

## 场景 → 去哪看

| 我要… | 看 |
|---|---|
| 连设备、认出被测应用和业务页面 | 本文 §一 |
| 踩坑速查（连不上 / 日志消失 / dump 失败 / 计数失真） | 本文 §二（18 条） |
| 搭多路监测、串口读数判定、画面级监测、复测前准备 | `references/serial-and-monitoring.md` |
| 测试后取证、录屏采集、照片还原日志、NDK 交叉编译 | `references/evidence.md` |
| 写 pytest UI 自动化、自绘页断言、flaky 判定、反编译取证 | `references/ui-automation.md` |
| 把结论回填测试用例表 xlsx | `references/xlsx-writeback.md` |
| 报告怎么写、编号怎么定 | 本文 §五 |
| 用例从哪来、缺陷汇总到哪、整条链怎么走 | `qa-test-chain`（总控：需求审计 → 用例 → 评审 → 执行 → 缺陷/报告 → 回填） |

## 一、接入设备

```bash
adb connect 192.168.2.x:5555
adb devices -l
```

连不上时的排查顺序：
1. `ping` 确认主机可达（同网段通常 1ms）
2. `arp -a | grep <ip>` 拿 MAC
3. 尝试 `adb connect <ip>`（默认 5555）
4. **5555 报「目标积极拒绝」= 设备侧没开网络 adb**，需 USB 接上后 `adb tcpip 5555`，不是 IP 问题
5. 需要更大范围排查时用 Python asyncio 扫端口（bash 的 `/dev/tcp` 循环太慢）

识别设备是什么：`getprop` 拿型号/系统，截图比读文档快 —— `adb exec-out screencap -p > shot.png` 再直接看图。**开机在当前页可能只是设置页，别急着定性，配合下列命令一起判断。**

### 定位「被测应用」和「业务页面」（很实用的三招）

```bash
# 1. 列第三方包 + 安装路径
adb shell "pm list packages -3 -f"

# 2. 列出每个包的业务 Activity 类名——类名往往直接暴露业务语义
adb shell "dumpsys package <pkg> | grep -oE '<pkg>/[A-Za-z0-9_.\$]+'" | sort -u
# 例：com.ali.shcema/...activity.EnterAndExitMainActivity → 出入库主界面
#     com.ali.shcema/...view.face.FaceScanActivity    → 人脸扫描
#     .../MaterialByDocumentActivity                  → 物料选择页

# 3. 包名/类名猜不出时，看安装时间 + 版本，与上一轮报告里的版本基线对照
adb shell "dumpsys package <pkg> | grep -E 'versionName|firstInstallTime|lastUpdateTime'"
```

USB 设备也能反推硬件：`lsusb` 看厂商 ID（如 `0x4b43` = 佳博标签打印机、`222a` = ILITEK 触摸屏、`4b43:3538` 等）。
**只挂 adb 一条连接 = 业务还没起；出现到后端的长连 = 已进业务页**，可用作「用户是否开始操作」的判据。

## 二、环境关键坑（必读）

| 坑 | 现象 | 解法 |
|---|---|---|
| **adb server 被回收** | 每次独立 Bash 调用都出现 `daemon not running`，已连接设备掉线报 `device not found` | 同一命令内完成 `adb connect` + 操作；或 `adb start-server` 后 `sleep 2` |
| **daemon 重启慢** | daemon 被杀后重新拉起需 30~50s | 采集脚本必须带重连循环；验证时至少等 30s 再判断失败 |
| **`nohup ... &` 会被回收** | 前台 Bash 调用结束即被杀 | 监测必须用**托管后台任务**（run_in_background），不要 nohup |
| **中文输出乱码** | Windows 下 `ipconfig`/`arp`/`tasklist` 输出被 grep 当 binary | 管道加 `iconv -f GBK -t UTF-8` |
| **`ss` 输出带方括号** | 对端是 `[::ffff:<REDACTED_PRIVATE_IP>]:18011` | grep 匹配时**不能带** `]`，只 grep 端口号 |
| **无 root，fd / 串口不可观测** | `su` not found；`/proc/<pid>/fd`、`/proc/tty/driver/serial` 均 `Permission denied` | **fd 轮询方案直接作废**，别沿用老脚本；替代面见 `references/serial-and-monitoring.md` 的「串口 / 内核观测」 |
| **dmesg 可读但噪声极大** | 无过滤时 1 分钟 170KB，多数是自身 adb 命令触发的 avc 拒绝 | 必须「关键词白名单 + 墙钟前缀」，写法见 `references/serial-and-monitoring.md` |
| **logcat 字段位置** | `09-14 14:44:45.145 1709 1709 W System.err: ...` | level=`$5`，tag=`$6`（`$1`日期 `$2`时间 `$3`PID `$4`TID） |
| **摄像头 FPS 刷屏** | `ExtCamDevSsn ... debugShowFPS` 每秒 1 条 | 过滤流里先 `case *debugShowFPS*|*ExtCamDevSsn*) ;;` |
| **`logcat -d \| grep` 会挂死** | daemon 抖动窗口内执行，报 `waiting for device` 后一路卡到 SIGTERM（**假象像"设备离线"，实为管道+daemon 竞争**） | **先落盘、再本地筛**：`adb logcat -d -t 8000 > recon/xx.txt` 后本地 grep（`adb -b crash` 同理）；连接与目标命令务必同一条命令内 |
| **adb server 反复自杀** | 连续多次 `daemon not running; starting now`，每轮都掉设备 | 每次调用开头 `adb start-server >/dev/null; sleep 1; adb connect <ip>:5555`，**不要依赖上次的会话** |
| **并发 adb 命令互相踩** | 多个 adb 命令并行发起时随机报 `device not found`，串行则完全正常 | 驱动内加**全局可重入锁**强制串行；不要并行发起 adb 调用 |
| **`logcat -c` 权限不足** | `logcat: failed to clear the 'main' log`（定制 ROM 未授予 log 权限） | **降级不中断**：记录当前总行数作基线，只分析基线之后的尾部日志 |
| **pytest 解释器选错，`--html` 直接报错** | `error: unrecognized arguments: --html=...`，或 `No module named pytest` —— 用了系统 Python（pytest 9.x，**没装 pytest-html**）或裸 `python` | **先探测再固定**：`<py> -c "import pytest_html,pytest;print(pytest.__version__)"`，报错就换下一个候选解释器。本机已验证可用：`~/.workbuddy/binaries/python/envs/default/Scripts/python.exe`（pytest 8.4.2 + pytest-html + openpyxl + pillow）。**必须 cd 到工程根目录**再执行，否则 `pytest.ini` 读不到、`--html` 等 addopts 失效 |
| **`uiautomator dump` 偶发失败** | 息屏或渲染中途 dump 报错、层级为空 | 先 `input keyevent 224` 唤醒屏幕；dump 重试 3 次 |
| **★ `uiautomator dump` 在「持续刷新」界面上【必然】失败** | 报 `ERROR: could not get idle state`，重试多少次都一样。典型：相机预览（30fps 连续出帧）、高频刷新（120ms/次）的界面 | **重试无意义，改走截图路径**：`screencap` + 图像分析（见 `references/serial-and-monitoring.md`「画面级监测」）。注意**改成 `ImageView` 静态帧显示也救不了**——只要刷新间隔够短（实测 120ms），UI 仍永远不 idle |
| **★ 设备 `adb pull` 后判断「是否拉取成功」用 stdout 会永远失败** | `subprocess` 里检查 `"1 file pulled" in r.stdout` 恒为 False（实测该字符串走 **stderr**） | 改用 **文件存在 + `os.path.getsize() > 2000`** 判定；`subprocess.run(..., text=True)` 另补 `encoding="utf-8", errors="replace"` |
| **长任务看不到中间输出** | 管道 `\| tail` 有缓冲，脚本跑完才出结果 | 用 `run_in_background` 托管，或重定向到文件后再读 |
| **管道里 grep 导致「日志变少/信号消失」** | `adb shell "logcat -v time \| grep -iE 'xxx'"` 做**限时流式监听**时，grep 在 stdout 非终端下是**块缓冲**；到点 kill 掉进程时缓冲区未刷新数据**整批丢失**。典型症状：监听 30s 得 37 行、监听 180s 只 27 行（与时长无关），且内容全是窗口最开始一瞬。极易被误判为「设备 logcat 缓冲太小」或「心跳/连接断了」 | **不要在 adb shell 管道里做过滤**：把原始流回本地，在脚本侧过滤。且必须**持续排空管道**（独立线程/进程读），否则管道写满会让设备端 logcat 阻塞。**任何"信号消失"结论，先做第二数据源交叉验证**（如全量 `logcat -d`）再下判断 |

> 串口 / 内核观测（无 root 怎么办）、`dmesg` 增量采集的正确写法 → `references/serial-and-monitoring.md`。

## 三、搭监测（测试前）

写 `monitor.sh`：三路起步（**全量日志** / **应用过滤流** / **触控轨迹**），实测最有价值的是加满下面 5+2 路，全部 `run_in_background=true` 托管、带自动重连：

| 流 | 命令 / 方法 | 作用 |
|---|---|---|
| 全量日志 | `logcat -b main,system,crash,events -v threadtime` | 兜底，一切争议的最终证据 |
| 应用过滤流 | 全量中按关键词分流（先剔 FPS 噪声） | 快速定位 |
| 触控轨迹 | `getevent -lt` 抓 `BTN_TOUCH` + `ABS_MT_POSITION_X/Y` | 带坐标才能还原「点了哪儿」 |
| 网络连接 | `ss -tn` 每 5s，**排除 `:5555`** 后统计业务连接 | 连接泄漏 / 后端断连 |
| 前台 Activity 变化 | `dumpsys window \| grep -a mCurrentFocus \| tail -1`，仅变化时记录 | 页面轨迹，性价比最高 |
| 内存采样 | `dumpsys meminfo` 每 60s | 泄漏趋势 |
| 专用 crash buffer | `logcat -b crash -v threadtime`（**不加过滤**） | 崩溃堆栈专用，永不被刷掉 |

> ⚠️ **`grep -m1 mCurrentFocus` 是陷阱**：`dumpsys window` 首行 `mCurrentFocus` **恒为 `null`**，真实前台窗口在**第二行**。用 `-m1` 会导致页面变化**永远检测不到**（曾全程误报"无变化"）。轮询脚本投用前，**先手动切一次页自验能测到变化**。

> 监测文件命名、`peek.sh`、画面级监测（颜色掩膜）、从帧还原屏幕数值、复测前读上一轮报告 → `references/serial-and-monitoring.md`。

## 四、测试后取证（最小集）

按序跑，完整 11 步见 `references/evidence.md`：

```bash
# 1. 崩溃扫描（先排除致命问题）
grep -iE "FATAL EXCEPTION|ANR in|tombstone|SIGSEGV|beginning of crash" full.log
# 2. 日志级别分布 / E 级归类
awk 'NF>=6{print $5}' app.log | sort | uniq -c | sort -rn
awk '$5=="E"{print $6}' app.log | sort | uniq -c | sort -rn
# 3. 页面路径与生命周期配对
grep -E "wm_on_(create|resume)_called" app.log
grep -oE "wm_on_[a-z_]+_called" full.log | sort | uniq -c | sort -rn
# 4. 栈 / 内存 / 连接（三件套查资源泄漏）
adb shell "dumpsys activity activities | grep -E 'ActivityRecord|Hist'"
adb shell "dumpsys meminfo <pkg> | grep -E 'TOTAL|Native Heap|Dalvik Heap|Views|Activities'"
adb shell "ss -tn 2>/dev/null"
# 5. 收尾截图 + 当前 UI 文本
adb exec-out screencap -p > shot_end.png
adb shell "uiautomator dump /sdcard/ui.xml >/dev/null; cat /sdcard/ui.xml" | grep -oE 'text="[^"]+"'
```

> 取证的核心不是"跑完命令"，而是**别把"没看到"当"没发生"**：文件被覆盖删掉 ≠ 没保存；日志静默 ≠ 没数据；接口名像什么 ≠ 用途是什么。三条铁律与对应反编译方法在 `references/evidence.md`。

## 五、出报告

- **版本化归档**：报告按 `xxx测试报告.md` / `xxx复测报告2.0.md` / `xxx复测报告3.0.md` 迭代，放在用户指定的设备目录下
- **必带「复测结论速览」表**：列出 各版本结论 + 本轮结论 + 趋势，让遗留问题一眼看出「第几版仍未修复」
- **缺陷双轨编号**：C = 候选（待确认）/ D = 已确认；4 步确认 = 稳定复现 / 违反契约 / 跨证据一致 / 非环境抖动
- **每条缺陷给证据**：日志原文 + 具体数值 + 文件行号，不写「疑似/可能」
- **缺失输入必须索取，不编造**：若关键指标（如称重读数）确实未打点、日志无记录，就如实写「本轮未采集到」并说明缺口原因，同时向用户索取现场读数，并建议开发补日志。**但索取前务必先按 `references/serial-and-monitoring.md`「串口观测」第 5 步的完整 tag 分布复核一遍**，避免把「我没搜到」当成「应用没有」而白问一轮
- **设备侧人员数据完整性**：人脸识别类终端要单独核「人员接口返回的 `faceCharacteristic` 是否为空」。实测 13 人中 9 人为 `null`（仅 4 人有特征值）→ 这些人**必然无法识别**。人脸识别失败的根因经常不在检测/算法，而在**后端档案缺特征值**，一条接口返回即可定性，比反复调阈值高效得多
- **稳定性结论要分维度**：别只写「无崩溃」就下结论，崩溃 / 内存 / Activity / 连接 要分开说

## 六、可测性建议（交给开发）

发现核心指标无法离线核验时，主动产出补日志建议，例如称重链路：

```
SerialPort raw=<原始报文> parsed=<解析值>g net=<净重>g display=<屏显>g
```

一行日志即可让后续每轮复测从「人工目视」升级为「数据核验」。

## 七、设备端 UI 自动化（只在要写 pytest 工程时看）

多轮重复回归时，把手工流程升级为可复跑工程；已在 RK3568 / Android 11 晨检仪跑通（36 条用例 / 全量约 14 分钟）。

- **选型**：原生 `adb shell uiautomator dump` + `screencap`，**不要** uiautomator2 / Airtest 的 agent 模式（内网推不上去）。
- **分层铁律**：用例层不出现裸 adb，驱动层不含业务断言（`framework/` `pages/` `tests/`）。
- **全自绘页**（dump 只剩空壳）：用**几何量 + 颜色签名**造隐形 id；点击坐标必须 `cv2.matchTemplate` 动态求，**禁止硬编码**；门限由实测分布定，不能拍脑袋。
- **"某步没采到"必按序归因**：① 界面是否换了呈现位置（扫全屏，别只盯预期控件）→ ② 是否被自己的阈值滤掉 → ③ 才是采样率。**"没采到" ≠ "不存在" ≠ "漏采"**。

> 完整方法（四步落地法、三步归因、取证铁律四条线、反编译确认请求体、定位器铁律、一致性用例、flaky 三态判定）→ `references/ui-automation.md`。

## 八、回填测试用例表（xlsx）

改前先备份、检查 `~$xxx.xlsx` 锁文件；**只增不改**（已有编号/模块/预期结果一律不动，只填「实际结果 / 测试备注」）；编号续接、格式对齐。

> 完整规则与核验方法 → `references/xlsx-writeback.md`。表格读写走 `tencent-docs-sheetagent` 委派。

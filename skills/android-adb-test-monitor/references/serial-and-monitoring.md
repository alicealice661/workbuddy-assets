# 串口观测与多路监测

> 主文件：`../SKILL.md`；本文件承载「§二 串口/内核观测」与「§三 搭三路监测」的完整细节，仅在需要搭监测或做串口判定时加载。

## 串口 / 内核观测（无 root 设备）

想监测称重串口（`/dev/ttySx`）时，按下列顺序找可用手段：

1. `su 0 id` / `id` —— **先确认有没有 root**，没有就直接放弃 fd 路线；
2. `cat /proc/tty/driver/serial` —— 有 rx/tx 计数，**最理想**（无 root 时通常 Permission denied）；
3. `cat /sys/class/tty/` —— 只列设备名，不给占用状态；
4. **`dmesg`** —— 一般 shell 可读，作为替代观测面（SELinux 拒绝 / USB / mmc / OOM / 驱动事件）；
5. **应用自身的 logcat 串口日志** —— 最高优先级，往往比内核观测更有价值：
   - 至少会打「打开/关闭」：`SerialPortHelper: /dev/ttyS8 串口已经打开`、`serial_port: Opening serial port /dev/ttyS1 with flags 0x2` / `open() fd = 85`
   - **部分应用会打原始读数**，例如 `MaterialByDocument: 串口收到 hex=0A0D203030303030 ascii=00000`（实测 **10Hz**，帧结构 `\n\r` + 符号位 + 5 位 ASCII 数字）→ **可直接做精度/漂移/稳定性离线核验**

> ⚠️ **判定「应用不打点」前必须做两件事，否则会误判**（踩过坑）：
> 1. **扩大关键词**：不要只 grep `串口/serial/ttyS`，读数打点常用**业务 tag + 中文文案**（如 `串口收到`、`重量`、`读数`）。先跑 `awk '$5=="I"{print $6}' app.log | sort | uniq -c | sort -rn` 看全部 tag 分布，再定向 grep。
> 2. **换检索窗口**：读数往往**只在进入某个业务页之后**才产生。测试前采的那段日志里当然 0 命中 —— 断言「0 命中 = 应用不打点」是把「窗口内没有」当成了「全量没有」。
>
> 正确做法：**测试结束后在完整日志上复核**，且按 tag 归类看一遍再下结论。

> 若确认真的一条都拿不到：**如实写「本轮无法从数据侧核验」，不编造**，同时向用户索取现场人工读数，并把「补关键路径日志」作为可测性建议交给开发。

### 串口读数可直接用于称重判定的三个量

拿到 `ascii=` 读数后（数值单位/分辨率需向现场确认，实测有「分辨率为 50 整数倍」的秤）：
1. **稳定平台值**：连续相同值 ≥5 次（≈0.5s）视为一次稳定称重 → 与该负载的标准值比对得精度
2. **零点漂移**：空载时读数的长期分布（含负值，实测出现 `-00400`）
3. **取放瞬间跳变**：加载/卸载事件前后的极值差 → 判断是否「移动中取瞬时值」

**dmesg 增量采集的正确写法**（否则体积爆炸）：

```bash
# 只保留白名单关键词 + 每行加墙钟前缀，便于与操作时间对齐
NEW=$(printf '%s\n' "$RAW" | awk -v last="$LAST" '{t=$0; sub(/^\[ */,"",t); sub(/\].*/,"",t); if (t+0>last+0) print}')
printf '%s\n' "$NEW" \
  | grep -iE "ttyS|uart|serial|usb|dwc3|mmc[0-9]|watchdog|oom|lowmemory|killed|died|reboot|panic|avc: denied.*app=" \
  | sed "s/^/$TS | /" >> "$DMESG"
# 白名单后仍体积过大时，再排除自身命令噪声：
#   grep -viE "healthd: battery|logd: logdr"
```

## 搭三路监测（测试前）

写一个 `monitor.sh`，三路并行流 + 自动重连：

1. **全量日志**：`adb shell logcat -b main,system,crash,events -v threadtime`
2. **应用过滤流**：从全量中按关键词分流（应用包名 / 业务词 / 崩溃词），先剔除 FPS 噪声
3. **触控行为轨迹**：`adb shell getevent -lt | grep --line-buffered BTN_TOUCH`
   - 作用：拿到每次点击的 DOWN/UP 时间戳，用于「用户动作 ↔ 日志」对齐
4. **（可选）网络连接采样**：每 5s 统计一次 `ss -tn` 的目标端口连接数

分配置文件：`full_<尾号>.log` / `app_<尾号>.log` / `touch_<尾号>.log` / `net_<尾号>.log`（**多设备时按 IP 尾号区分**，避免与历史设备日志混淆）。每个开头写一行 `==== BASELINE <时间> ====` 作为基线标记。

再写一个 `peek.sh [app|full|touch|err|mark|size] [行数]` 方便随时拉数据。

启动方式：`run_in_background=true` 跑 `bash monitor.sh`，**等 30s 以上**再验证文件是否在长。

### 建议加满 5+2 路（实测最有价值的组合）

| 流 | 命令 / 方法 | 作用 |
|---|---|---|
| 全量日志 | `logcat -b main,system,crash,events -v threadtime` | 兜底，一切争议的最终证据 |
| 应用过滤流 | 全量中按关键词分流 | 快速定位 |
| 触控轨迹 | `getevent -lt` 抓 `BTN_TOUCH` + **`ABS_MT_POSITION_X/Y`** | 带坐标才能还原「点了哪儿」 |
| 网络连接 | `ss -tn` 每 5s，**排除 `:5555` 后**统计业务连接 | 连泄漏 / 后端断连 |
| **前台 Activity 变化** | `dumpsys window \| grep -a mCurrentFocus \| tail -1`，**只在变化时记录** | 页面轨迹还原，性价比最高的一条 |
| **内存采样** | `dumpsys meminfo`（系统 RAM + 关键应用 RSS）每 60s | 泄漏趋势 |
| **专用 crash buffer** | `logcat -b crash -v threadtime`（**不加关键词过滤**） | 崩溃堆栈专用，永不被刷掉 |

> ⚠️ **`grep -m1 mCurrentFocus` 是陷阱（2026-09-23 实测踩坑）**：`dumpsys window` 输出的**首行 `mCurrentFocus` 恒为 `null`**，真实前台窗口在**第二行**。用 `-m1` 会让页面变化**永远检测不到**——曾导致 180 秒轮询全程误报"无变化"，恰好漏掉用户真实操作。
> **正确写法**：`dumpsys window | grep -a mCurrentFocus | tail -1` 或 `dumpsys activity activities | grep -a ResumedActivity`。轮询脚本务必先用"手动切一次页"自验能测到变化，再投入使用。

> 触控/网络/UI/内存流的实现细节：见工作区 `monitor59.sh`、`extra59.sh` 可直接复制改造。

### ★ 画面级监测：颜色掩膜自动判别「画面上画出来的东西」

适用场景：**界面持续刷新导致 `uiautomator dump` 完全不可用**，但仍需量化记录界面状态 ——
例如目标检测框（数量/位置/类别颜色）、状态指示灯、告警色块。此法已在掌部识别 APK 上 74 帧实测验证。

思路：**已知配色 → 逐通道查表求掩膜 → 计数 + 求包围盒**，全程纯 PIL（C 速度）。

```python
from PIL import Image, ImageChops
# 预生成查表（一次），TOL 取 26 左右
lut = [255 if abs(v - R) < TOL else 0 for v in range(256)]
r_ch, g_ch, b_ch = im.convert("RGB").split()
m = ImageChops.multiply(ImageChops.multiply(r_ch.point(lut_r),
                                            g_ch.point(lut_g)),
                        b_ch.point(lut_b))
cnt  = m.histogram()[255]     # 该颜色的像素数（超过阈值即认为存在）
bbox = m.getbbox()            # 该颜色的包围盒（判断位置：居中 / 贴边 / 落在空白区）
```

关键经验：
- **该机 Python 3.12 没有 numpy**（`ModuleNotFoundError: No module named 'numpy'`）。
  不要写 `import numpy`，用上面的 PIL 查表法。
- **必须限定分析区域**：截图含右侧信息面板，面板里的同色文字/色条会被误计。
  先量出预览区宽度，只分析该区域（例：`im.crop((0, 0, 1500, h))`）。
- 掩膜 `histogram()[255]` 计数用于「有/无」判定；`getbbox()` 用于「落在哪」判定 ——
  **两者结合才能区分"正常检出"与"高置信度误报在空白区域"**。
- 抓帧用 `screencap -p /sdcard/x.png` + `pull`（不要用 `exec-out` 重定向，
  Windows/Git Bash 下会做换行转换破坏 PNG）。
- 用 **STOP 文件**做优雅退出（脚本每轮检查），比 kill 进程干净。
- 帧归档只保留最近 N 帧（脚本内按期号清理），否则长时间监测会撑爆磁盘。
- **局限**：读不出界面文字。需要具体数值时，对存下的帧做 `crop` + 放大 + 增强后人工读（见下节）。

### ★ 从存下的帧还原「屏幕上的分数/数值」并出对照证据图

颜色掩膜只能告诉你「框是什么颜色」，**拿不到具体分数**。监测脚本若只记了主色，用下面的做法补齐成「有分数」——实测从 640×480 抓帧里清楚读出了 `band=0.0724 nail=0.0004 ring=0.4199 unknown=0.0533 yes=0.4541`。

```python
from PIL import Image, ImageEnhance
im = Image.open(frame).convert('RGB')
c = im.crop((640, 590, 1360, 670))                     # ① 先粗裁定位数值条（屏幕下方）
c = c.resize((c.width*4, c.height*4), Image.LANCZOS)   # ② 放大 ×3~×5
c = ImageEnhance.Contrast(c).enhance(1.5)              # ③ 提对比
c = ImageEnhance.Sharpness(c).enhance(2.0)             # ④ 锐化
c.save(out)
```

- **数值条/状态条的位置要先用 PIL 量**，别按阅读器显示的坐标猜：逐行统计某段 x 范围的平均亮度，**黑底条的亮度会明显塌陷**（实测 y 534–566 处 154 → 52），据此定 y 区间。
- 局部细节（指甲、戒指、异物形状）同样可辨：`crop + resize(LANCZOS, ×3~×9) + Contrast 1.35 + Sharpness 1.8~1.9`。
- **拼「对照证据图」最能说服供应商/开发**：把两帧同区域裁图纵向拼接，每格上方用 `C:/Windows/Fonts/msyh.ttc`（正文）/ `msyhbd.ttc`（标题）写一行结论 + 一行数据，比例不同的图先等比缩放居中到统一画布再贴。
- **★ 同一对象必须跨帧交叉验证**：同一个物理目标（戒指/创口贴/指甲）在相邻帧里的分数可能天差地别（实测同一枚戒指 3 秒内 `0.0042 → 0.9863`，235 倍）。**单看一帧会把它判成「识别正确」或「完全失效」，都是错的。** 给任何关键帧定名前，先扫 ±5 帧同区域对照。
- **★ 命名即结论**：证据文件名要带判定（`01_美甲手_判正常_漏判nail_yes0.917.png`），不要用中性名（`01_裸手平放_判正常.png`）。中性名会在后续引用时把错误结论带出去。
- **现场 ground truth 优先**：手上戴没戴戒指/美甲、物体怎么摆的，**问人比看图可靠**。图像推断只用于确认，不用于定性。

### 复测场景：先读上一轮报告，再设计监测

进新设备前**先找该设备/模块的历史报告**（用户桌面通常有 `xxx复测报告N.0.md`），重点抓两样：
1. **上轮「缺证据」的项** —— 例如「ADB 未接入，只有截图无堆栈」，那本轮第一优先就是**补上对应采集流**（crash buffer / net / logcat）；
2. **上轮遗留未验证的功能项** —— 排进本轮盯防清单，并在报告里逐条给「已验证/仍阻塞」结论。

把上轮报告的待办**直接转成本轮采集目标**，比通用套路有效得多。

测试前另存基线：进程/PID、前台 Activity、`ss -tn`、`dumpsys meminfo`、串口设备、USB 设备、截图 —— 写成 `baseline_<尾号>.md`。

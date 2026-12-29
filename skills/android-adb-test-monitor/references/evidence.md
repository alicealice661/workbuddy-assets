# 测试后取证清单与方法

> 主文件：`../SKILL.md`；本文件承载原 §四 全部内容：取证命令清单、真人操作型采集范式、照片还原、NDK 交叉编译、高价值判据、计量/营养类业务校验。
> 主文件 §四 只保留最常用的 6 条命令，逐项取证时再读这里。

## 总览（测试结束后按序跑）

按顺序跑，缺一不可：

```bash
# 1. 崩溃扫描（先排除致命问题）
grep -iE "FATAL EXCEPTION|ANR in|tombstone|SIGSEGV|beginning of crash" full.log

# 1b. ★ ANR 根因定位（有 root 时最硬的一招；实测 RK3568/Android 11 终端可用）
#  /data/anr/ 按时间留存多份 traces —— 文件份数≈该问题复现次数，是「稳定复现」的直接证据
adb shell "su 0 ls -l /data/anr/"
#  只抽 main 线程堆栈段（比读整份 traces 快得多）
adb shell "su 0 sed -n '/^\"main\"/,/^$/p' /data/anr/anr_<时间戳>" | head -30
#  ★ 跨多份 ANR 文件比对 main 堆栈：堆栈一致 = 同一根因稳定复现，可直接定 D 已确认；
#    不一致（一份卡 Camera、另一份卡 GreenDAO）= 同场景下存在多个主线程阻塞点，要分别记。
#  实测到的三类阻塞：Camera.stopPreview() Binder 阻塞、GreenDAO insertOrReplaceInTx 等待锁、串口读阻塞。
#  ANR 弹窗标题 = 应用 label（可借此确认应用自称名：如本机弹「体脂秤测试没有响应」而 label 实为"体脂秤测试"）；
#  按钮 bounds：android:id/aerr_close（关闭应用）、android:id/aerr_wait（等待）。

# 2. 日志规模与级别分布
awk 'NF>=6{print $5}' app.log | sort | uniq -c | sort -rn

# 3. E 级日志归类（去可变数字后 uniq -c）
awk '$5=="E"{print $6}' app.log | sort | uniq -c | sort -rn

# 4. 页面路径还原（生命周期时间轴）
grep -E "wm_on_(create|resume)_called" app.log

# 5. 生命周期配对（create 次数 vs destroy 次数）
grep -oE "wm_on_[a-z_]+_called" full.log | sort | uniq -c | sort -rn

# 6. Activity 回退栈（查栈泄漏）
adb shell "dumpsys activity activities | grep -E 'ActivityRecord|Hist'"

# 7. 内存（PSS / Native Heap / Activities / Views）
adb shell "dumpsys meminfo <pkg> | grep -E 'TOTAL|Native Heap|Dalvik Heap|Views|Activities'"

# 8. 连接数（查连接泄漏）
adb shell "ss -tn 2>/dev/null"

# 9. 页面启动耗时（体验问题）
grep "wm_activity_launch_time" full.log

# 10. 当前截图
adb exec-out screencap -p > shot_end.png

# 11. 当前 UI 控件文本（找界面元素/读数）
adb shell "uiautomator dump /sdcard/ui.xml >/dev/null; cat /sdcard/ui.xml" | grep -oE 'text="[^"]+"'
```

### ★ 真人操作型功能流程：截图序列 + 双源采集（实测最优范式）

**场景**：功能流程必须**真人配合**（刷脸、放手、答题），无法脚本驱动，且窗口只有几十秒。

**采集命令（主方案：录屏；`run_in_background=true` 跑，全程不清 logcat）**：

```bash
D="-s <ip>:5555"
adb $D shell "svc power stayon true"                      # 防熄屏录到黑屏
adb $D logcat -v threadtime > recon/live_logcat.txt 2>&1 & LP=$!
adb $D shell "/system/bin/screenrecord --bit-rate 12000000 --time-limit 90 /sdcard/rec.mp4"
kill $LP; adb $D pull /sdcard/rec.mp4 recon/
# 之后 cv2.VideoCapture 抽帧：step = round(fps / sample_fps)，2 fps 足够判页面推进
```

**★ 采集方式性能：必须录屏，不要逐帧 screencap（2026-09-24 实测，会直接导致漏测）**

| 方式 | 实测速率 | 评价 |
|---|---|---|
| 逐帧 `screencap`（含设备端循环下发） | **0.25 fps** | ❌ 必然漏掉耗时短的步骤 |
| `/system/bin/screenrecord` 录屏 | **54 fps**（1920×1080） | ✅ 主方案，零漏采，可任意抽帧 |

- **瓶颈不在 adb 往返**：设备端本地 `screencap` 仅 **172ms/帧**；真因是**亮屏彩色页 PNG 编码**——帧体积 1.88MB，编码约 **4s/帧**。曾误判为 adb 往返慢，改用「设备端循环一次性下发」，20s 仍只采到 20 帧。
- **实际教训**：以 **2 秒间隔**截图，**漏掉了「第 1 步进行中」状态**，复盘时误以为流程"跳过了这一步"。起初归因为**采样率不足**，后经**逐帧扫描推翻**——真因是**判据阈值把该阶段整段滤掉**（见 `ui-automation.md`「三步归因法」）。**归因前务必逐帧扫描坐实。**
- 录屏 `pull` 后**抽帧**再分析：既得到细粒度时序，又能按需保留关键帧，文件还远小于 50 张 PNG（8s 录屏约 7.5MB vs 50 帧约 83MB）。
- 逐帧截图仅保留用于**取原始 PNG 关键帧**（降级用途）。
- **`pull` 下来的 mp4 要给 cv2 分析时，路径不能含中文**（`cv2.VideoCapture` 不支持非 ASCII）→ 先 pull 到系统临时 ASCII 路径分析，再把文件拷回工作目录留存。

要点：
- 帧存**设备端**目录，结束后整目录 `pull`。
- 单帧 png 约 1.8MB（1920×1080 彩色页）。
- **先按文件大小排序**即可粗判页面类型：不同页面字节数明显不同（**明显异动处就是页面切换点**），比逐帧打开快得多。
- 用 `logcat` 的 `START u0{...} from uid ...` / `Displayed` 精确定位流程起止与跳转链，与帧号对齐。

**★ 双源采集（缺一不可，任一缺失不得径直判「未走通」）**：

| 源 | 取法 | 负责证明 |
|---|---|---|
| ① 界面证据 | 上述截图序列 + `logcat` Activity 跳转 | **流程路径**（走过哪些步、顺序） |
| ② 落盘数据 | `shared_prefs` 结果字段、业务侧产物目录（抓拍/导出文件） | **结果正确性**（业务值对不对） |

实测案例：界面证据全部丢失的情况下，靠「业务抓拍目录（**文件名 = 毫秒时间戳**，每次流程固定 3 张，环节可从画面辨认）+ `shared_prefs` 结果字段」**完整还原了一次完整流程**，证据强度不低于截图。

其他可用的落盘断言源：
- **`shared_prefs/<pkg>_preferences.xml`**：`run-as <pkg> cat shared_prefs/*.xml`（应用可 debug 时直读，**明文 JSON/XML 常见**）→ 配置类断言的最优源。
- **业务产物目录**：形如 `/sdcard/<业务名>/<毫秒时间戳>.<ext>`，**文件名即时刻**，可直接反推事件时间线。
- **流程前后各存一份配置**，`diff` 出**本次流程新增/变更的字段** —— 比凭空列出全部字段高效得多。

**★ 采集脚本必先自验**：轮询/监测脚本启用前，**手动切一次页面确认能测到变化**再投入使用。否则会像下面这样静默失效：
`dumpsys window | grep -m1 mCurrentFocus` 首行恒为 `null` → 监测全程误报"无变化"（详见 `../SKILL.md` §三 的警示框）。

### 无法直连抓日志时：从实拍照片还原屏幕日志

对方（供应商 / 现场同事）只发来**拍屏幕的照片**时，照片上的日志区可以直接还原出原始分数与报错——**不要因为"拿不到 logcat"就放弃取证**。

```python
from PIL import Image, ImageOps, ImageEnhance
im = Image.open(src).crop((0, y1, W, y2)).convert('L')   # 先粗裁定位日志区
w, h = im.size
im = im.resize((1568, int(h * 1568 / w)), Image.LANCZOS)  # 放大到 1568 宽
im = ImageOps.autocontrast(im, cutoff=1)
im = ImageEnhance.Sharpness(im).enhance(2.0)
im.save(out)
```

要点：
- **放大到 1568 宽**是可读性上限，再宽会被压缩反而更难认
- 先粗裁读一次确认位置，再精裁；**日志区通常在画面下方 60%~80% 高度**，位置猜错就重裁，别硬猜内容
- 必须转灰度 + `autocontrast` + 锐化，对屏幕反光与摩尔纹效果明显
- 照片里的日志是**滚动快照**，很可能不是当前帧——读数要与界面上的框/文字交叉确认；两者打架时以能确定的那一帧为准
- 还原出的分数再与 `adb logcat -d` 历史缓冲对一次；缓冲区已滚掉就安排下一轮主动复现

### 附件抢救（微信 / IM 临时目录）

从微信收到的文件位于 `...\RWTemp\...`，**会被自动清理**，收到即归档，不要就地分析：

```bash
cp "<RWTemp路径>/xxx" "<目标目录>/"
md5sum "<源>" "<目标>"        # 校验一致再删源
```

本工作流已多次遇到「关键材料只存在于临时目录」，且用户桌面也发生过被清理的情况 —— **先复制、再分析、留 MD5**。

### 交叉编译 native 程序（NDK + CMake）

设备的 native 程序（算法 SDK demo、探针、二开验证）必须在主机侧交叉编译再推到设备跑。

```bash
# 1. 工具链：pip 装 cmake/ninja（各几十 MB），不必下大安装包
<python-env>/Scripts/pip.exe install cmake ninja

# 2. NDK（约 445 MB zip，下载约 6 分钟，解压后 2 GB+）
curl -L -o ndk.zip https://dl.google.com/android/repository/android-ndk-r25c-windows.zip
unzip -q ndk.zip -d /d/ndk

# 3. 配置 + 编译
export PATH="<python-env>/Scripts:$PATH"
cmake -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE=D:/ndk/android-ndk-r25c/build/cmake/android.toolchain.cmake \
  -DCMAKE_BUILD_TYPE=Release -DANDROID_STL=c++_static \
  -DANDROID_PLATFORM=android-24 -DANDROID_ABI=arm64-v8a \
  -DANDROID_TOOLCHAIN=clang -DANDROID_ARM_NEON=1 ..
ninja -j4
```

要点：
- ⚠️ **`-fuse-ld=gold` 在 NDK r23+ 已不可用**（GNU gold linker 被移除）。老工程里常见这个写法，**编译失败第一嫌疑就是它**，改成 `-fuse-ld=lld` 即可。
- 验证产物架构：ELF 的 `e_machine == 0xb7` 才是 AARCH64；`file` 命令在 Windows 上可能不可用，用 Python 读 ELF 头更稳。
- 运行时依赖的 `.so` **优先在工程包内 thirdparty 目录找**，避免从设备回捞；设备侧用 `LD_LIBRARY_PATH=.` 就地加载。
- `ANDROID_PLATFORM` 取低值（如 `android-24`）兼容性更好。
- 未定义宏若出现在**函数声明位置**，预处理器不展开、编译器当普通声明处理，**不阻塞编译**——不要看到未定义宏就判定编译失败，实际编一次为准。
- 产物可能很大（静态链接 OpenCV 等可达 40 MB+），推送前先确认体积与设备剩余空间。

### 高价值判据（经验）

- **连接数单调只增不减** → 连接泄漏的强判据。配合「Activity 栈深度」与「Native Heap 大小」三者互证，可判定为**系统性资源管理缺陷**而非偶发。
- **Activity 回退栈里同一 Activity 出现多个实例** + `Activities`/`ViewRootImpl` 计数超标 → 页面未 `finish()` 导致栈泄漏，其持有的 View/硬件资源/连接会一并滞留。
- **Native Heap 远大于 Dalvik Heap** → 泄漏在 native 层（摄像头 buffer / 算法 SDK / JNI 全局引用），不是 Java 层内存问题。
- **★ 算法类设备（识别/检测）专属判据**——评测"算法准不准"时，四条比"准确率"更有杀伤力：
  1. **双向失效**：不只统计漏判，**误报和漏判要同时给**。实测掌部识别 `ring` 类真戒指召回 1/3、无戒指误报 2/2 —— 单向看都发现不了。
  2. **输出不可复现**：同一物理目标在相邻帧分数跳变（实测 3 秒内 0.0042 ↔ 0.9863）。**这是最硬的一条**，因为现场"同一动作重做得到相反结论"无法用"样本不足"解释。建议补做「同一张图重复推理 N 次」验证确定性。
  3. **响应的是低层特征而非语义**：改变物体的**摆放方向**就跨类（实测同一创口贴竖放→"戒指"0.98、横放→"绷带"0.94）。说明模型学的是形状/朝向，不是"这是不是戒指"。
  4. **兜底类吞信号**：`unknown` 在无异物时也占 0.90~0.99，真实异常只在 1e-3 量级 → 信息量被兜底类吃掉。
  > 统计口径：不要只报"准确率"，要报**每类的召回 / 误报（各自分母）+ 分数分布区间 + 同帧一致性**。

### 业务数据真伪校验（营养/计量类终端）

**Atwater 系数自洽性校验**：`碳水×4 + 脂肪×9 + 蛋白×4`（kcal）→ `×4.184` 得千焦，与显示热量比对。
- 自洽（误差 <1%）→ 数据可信，客户端无换算错误
- 不自洽 → 先查**后端下发原文**（grep 接口 JSON），若后端就是脏值则是录入问题，**不计入客户端缺陷**
- 另需查逻辑约束，如「膳食纤维 ≤ 碳水化合物」

### 计量精度判定（称重类终端）

**优先走数据侧**：先按 `serial-and-monitoring.md`「串口 / 内核观测」的第 5 步确认应用是否打了串口原始读数。**若能拿到读数，精度判定就用日志做**（稳定平台值 / 零点漂移 / 取放跳变），不必依赖人工目视 —— 这一步能省掉整个「靠现场读数补数据」的往返。

**只能人工读数时**，用标准砝码测同一重量，**先看偏差方向，再看幅度**：

| 观测特征 | 结论指向 | 处置 |
|---|---|---|
| 偏差**单向且恒定**（如恒低 3%） | 零点漂移 / 标定系数错误 | 零点校准 + 标准砝码标定 |
| 偏差**双向**（同一砝码有时偏高有时偏低） | **排除单纯标定问题**；多半是**读数取值时机**（移动中取瞬时值）或**滤波不足** | 先做「静置 vs 取放瞬间」对照实验 |
| 偏差呈整千/整百倍（如 1kg→1克） | 单位换算 bug | 查单位转换代码 |

**「静置 vs 取放」对照实验（成本最低、结论最硬）**：
1. 砝码静置不动连续观察 30s —— 仍跳变 ⇒ 硬件/滤波问题
2. 静置读一次、取走瞬间读一次 —— 仅取放瞬间跳 ⇒ 取值时机问题

**多档标定**：500g / 1kg / 5kg 各测 3 次，单点不足以定性；误差随量程线性放大 = 系数问题，各档同幅偏差 = 零点问题。

**迭代复测时注意**：上一版若只给了「≤100g」这类单点乐观结论，本版要把区间和样本量一并核对 —— 新观测落在旧区间内不等于「未恶化」，可能只是旧版样本太少。

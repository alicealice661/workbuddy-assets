---
name: chrome-session-handoff
display_name: Chrome 登录态接管
display_name_en: Chrome Session Handoff
description: 复用本机 Chrome 的登录态做网页自动化（Playwright），并在后台系统里做只读侦察与表单填报。当需要自动化操作一个必须登录的网站（创作者后台、企业后台、SaaS 控制台等），而用户不希望/不能重新登录时使用。也适用于排查"为什么读不到浏览器 Cookie""为什么无法用真实配置启动自动化"。关键词：接管登录态、复用 Cookie、Chrome 被占用、Network/Cookies 锁定、playwright launchPersistentContext 失败、后台系统侦察、自动投稿、批量提交、can_edit 只读锁定、保存与发布的区别。
description_zh: "复用本机 Chrome 已登录的会话做网页自动化，免去重复登录；含后台系统只读侦察、表单填报，以及「读不到 Cookie」「Chrome 被占用」类故障的排查路径。"
description_en: Reuse an already logged-in local Chrome session for web automation without re-login, covering read-only recon, form filling, and troubleshooting for cookie or profile lock issues.
examples_zh:
  - 帮我用本机已登录的 Chrome 去后台读一下数据
  - 为什么我启动 Playwright 读不到浏览器的 Cookie？
examples_en:
  - Use my logged-in Chrome to read data from a backend
  - "Why can't Playwright read the browser cookies?"
category: developer-tools
version: 1.0.0
author: 明月照沟渠
---

# Chrome 登录态接管与网页自动化

目标：不改用户环境的前提下，复用其本机 Chrome 的已登录会话，驱动 Playwright 完成导航、侦察、填报。
**核心原则：先侦察、后动作；每一步都要落盘证据；遇到法律/实名/人脸类动作立刻停下问人。**

## 一、判断浏览器是否真的在运行（第一个坑）

- ❌ **不要用 `tasklist | grep chrome`** —— 在某些沙箱/会话下会**漏报 chrome.exe**，让你误判"没在运行"。
- ✅ 用 PowerShell：`Get-Process -Name chrome`（能拿到 PID / MainWindowTitle / Path）。
- ✅ **最可靠的信号是文件锁**：尝试复制 `%LOCALAPPDATA%\Google\Chrome\User Data\Default\Network\Cookies`，能复制成功 = Chrome 已释放配置。

```bash
cp "$LOCALAPPDATA/Google/Chrome/User Data/Default/Network/Cookies" /tmp/ck.db && echo "已释放" || echo "仍被占用"
```

## 二、Chrome 运行中时，Cookies 是读不到的（第二个坑）

`Network/Cookies` 被 Chrome 网络服务进程**独占锁**。以下方式**全部失败**，不要浪费时间：

| 方式 | 结果 |
|---|---|
| 普通 `cp` | Device or resource busy |
| Python `open()`（默认共享读） | PermissionError 13 |
| `[System.IO.File]::Open(..., FileShare.ReadWrite)` | 仍失败 |
| `esentutl /y src /d dst /vss` | 需管理员，非管理员报 `JET_errOSSnapshotNotAllowed (0x80070005)` |

**唯一可行路径：让用户完全退出 Chrome。**

注意：用户"关掉窗口"≠"退出 Chrome"。Chrome 常残留后台进程（尤其是开启了"关闭 Chrome 后继续运行后台应用"）。检测到锁未释放时，直接帮忙收尾：

```powershell
Get-Process -Name chrome | ForEach-Object { $_.CloseMainWindow() | Out-Null }   # 先温和关闭
Start-Sleep -Seconds 5
$left = @(Get-Process -Name chrome -ErrorAction SilentlyContinue)
if ($left.Count -gt 0) { $left | Stop-Process -Force }                            # 残留再强杀
```

> 强杀会丢失未保存的表单内容，但 Chrome 下次启动可恢复标签页。**执行前需向用户说明。**

## 三、复制最小工作副本（不要整份拷）

整份 `User Data` 可能有几百 MB（IndexedDB 往往占 90%）。登录态只依赖这几项：

```
Local State                     ← 加密密钥（app-bound，与 chrome.exe 路径绑定）
Default/Preferences
Default/Secure Preferences
Default/Network/Cookies         ← 关键
Default/Local Storage/          ← 很多站点的 token 存在 localStorage
Default/Session Storage/
Default/WebStorage/
```

要点：
- **必须用同一个 `executablePath`（chrome.exe）启动**，否则 app-bound 加密解不开，cookie 全废。
- 用 PowerShell 分项复制比 node `fs.cpSync` 稳（见坑四）。

## 四、`fs.cpSync` 复制含 leveldb 的目录会静默中断（第三个坑）

实测：node 中 `fs.cpSync` 复制 `Default/Local Storage` 时，**进程会无异常地消失**（无 stderr、无 finally 日志、无退出码信息），两次复现。

规避：用 PowerShell 逐文件复制，或干脆复制一次后加 `SKIP_COPY=1` 跳过。

## 五、后台任务不可跨轮存活（第四个坑）

用 `run_in_background: true` 启动的长流程 node 脚本，**在轮次切换后会被终止**，表现为日志断在中途、没有 FATAL、没有 finally 输出。

- 长流程自动化 → **前台运行 + 显式 `timeout`**（如 300000ms）。
- 若要等待用户操作（关闭浏览器、完成登录），把等待逻辑也放在同一次前台调用里，并把等待上限设为用户可接受的时长。
- **重定向别用 `$OLDPWD` 拼路径**：`cd X && ./run.sh > "$OLDPWD/../out.log"` 这种写法里 `$OLDPWD` 解析出的目录常常不存在，bash 会在**执行前**就 `No such file or directory` 退出——症状是「任务 0.9 秒就 completed、EXIT=1、目标日志根本没生成」，极易误判成脚本 bug。**重定向一律写绝对路径。**
- **优先用 `run_in_background: true` + `TaskOutput(block=true, timeout=600000)` 轮询**：实测 40 集逐集发布约 9 分钟（≈13 秒/集），一次 `TaskOutput` 阻塞即可等到结束，既避开前台 10 分钟上限，也不依赖跨轮存活。
- 一定要加：
  ```js
  process.on('uncaughtException', e => note('UNCAUGHT ' + e.message));
  process.on('unhandledRejection', e => note('UNHANDLED ' + e));
  process.on('exit', c => note('PROCESS_EXIT code=' + c));
  ```
  并在每次 `note()` 里同步写文件（`flush()`），这样被强杀也能看到进度到哪一步。

## 六、按文本点击：必须排优先级（第五个坑）

页面上同名文本常同时出现在**步骤条 / 面包屑 / 锚点导航**里（例如 `<div class="line-step-text">创建剧本</div>`），盲目取"最小面积元素"会点错。

```js
const rank = e => (e.tagName === 'BUTTON' ? 0 : e.tagName === 'A' ? 1 : 2);
// 排除：/line-step|step-text|breadcrumb|anchor/.test(className)
// 排序：先按 rank，再按面积从小到大
```

更稳的方式：优先用 Playwright 定位器 `button.arco-btn-text:has-text("创建剧本")`。

## 七、点击后处理新标签页

后台系统常用 `window.open` 打开表单。点击前后对比 `ctx.pages().length`，变多了就切到最后一个 page 并重新 `setDefaultTimeout`。

## 八、证据落盘规范

```
_upload_shots/   截图（PNG）+ 每一步的日志 txt
_domdump/        每步的 body 文本 / 表单字段 JSON / 可点控件 JSON / body HTML
```

`inspect.js` 这种「env 驱动」的通用侦察器值得直接复用：

| env | 含义 |
|---|---|
| `NAV_URL` | 目标地址 |
| `TAG` | 输出文件前缀 |
| `CLICK_TEXTS` | 逗号分隔，逐步点击的文本 |
| `WAIT_MS` | 每步等待毫秒 |

## 九、绝对不要自动化的事（红线）

满足任一条件，**立即停下、保留截图证据、交由用户本人操作**：

1. **人脸核验 / 活体检测** —— 无法也不应代做。
2. **签名、签署合同、电子签章** —— 具有法律效力。
3. **提交身份证号等实名信息** —— 隐私与合规。
4. **不可逆的账号决策**（如"身份绑定后不可更换""注销"）。
5. **付费、提现、授权扣款**。

只读侦察（导航、截图、导出结构）**永远安全**，可以先做尽做，把信息备齐再向用户要那一个动作。

## 十、标准流程模板

1. 探测 Chrome 是否运行 → 若运行，向用户说明并请其完全退出（必要时帮忙收尾）。
2. 复制最小工作副本 → 解析 `Network/Cookies` 确认目标域名 cookie 是否存在（这一步能提前判断用户是否已登录，无需启动浏览器）。
3. 用工作副本 `launchPersistentContext`，**headed** 启动（用户可现场补做登录/核验）。
4. 判定登录态 → 未登录则等待用户在可见窗口完成登录（给足等待时间并轮询检测）。
5. 逐页只读侦察：截图 + 导出文本/字段/控件/HTML。
6. 定位目标入口并点击 → **若弹出任何合同/授权/实名提示，立即停止并报告**。
7. 把「需要用户做的那一个动作」说清楚（位置 + 按钮名 + 预期状态变化），其余部分承诺自动完成。
8. 全程如实记录：成功的环节、失败的环节、失败原因、重试次数、证据路径。

## 十一、环境依赖

- Node + `playwright-core`，用 `executablePath` 指向本机 chrome.exe（无需 `playwright install` 下载浏览器）。
- Windows 路径含中文/空格时，在 shell 里务必加引号。
- 逻辑较多的代码**写进 `.py`/`.js` 文件再执行**，不要塞进 shell 一行命令里——命令中的 SQL `LIKE '%x%'` 会被安全策略误判为 cmd 的 `%VAR%` 语法而拦截。

## 十二、批量写入类后台的通用规律（实测自红果短剧创作者中心）

在后台里做「创建对象 → 逐条填内容 → 提交」这类长流程时，有 4 条反复踩到的规律：

### 1. 「保存」和「发布」通常是两回事

只点保存 → 内容写进草稿，列表的计数字段（`total_count` / `chapter_number`）**纹丝不动**。
必须点「发布 / 提交」→ 才真正注册进正式列表。

**判据**：不要看页面 toast，要看**列表接口返回的计数字段有没有 +1**。

### 2. 提交前先校验必填项，别指望默认值

新建的空白记录，编号/序号字段往往是**空的**，直接提交会报「请输入阿拉伯数字的序号」之类。
流程应是：取草稿 → 填内容 → **显式设置序号输入框** → 校验页面统计字数 → 再提交。

### 3. 平台会整本/整对象锁定

常见的锁定触发点：**达到配额上限**（如满 40 集）或**用户主动提交了某个流程**（如"提交评估"）。

- 检测方式：详情接口的 `can_edit` / `can_modify` 变 `false`，编辑器 `contenteditable="false"`。
- **这不是脚本 bug**。已锁定的对象**任何写入都会失败**，不要浪费轮次重试。
- 处理：把剩余数据单独存档（导出成独立文件），等解锁后复用同一套脚本续传；并把"为什么没传完"如实告诉用户。

### 4. 审核与统计是异步的

提交后紧跟着查，常看到 `safe_status=4`（审核中）、`word_number=0`。过几分钟到几十分钟会逐条转正常态。
**看到 0 不要判定失败**，隔几分钟复查一次即可。
实测窗口：40 集发完后约 **5-10 分钟**全部转 `safe_status=1` 并回填 `word_count`。

### 5. 满配额会自动触发下一步流程（别再手动点一次）

**先记住创建页的「剧本长度」是三档位单选（实测 radio value）**——这决定你要发多少集：

| 选项 | radio value | 配额 | 后端字段 |
|---|---|---|---|
| 长篇剧本（80集完稿） | 1 | 80 集 | `length_type=1` |
| **中短篇剧本（60集完稿）** | **2** | **60 集** | `length_type=2` |
| 短篇剧本（40集完稿） | 3 | 40 集 | `length_type=3` |

**60 集不需要拆本**：选 `中短篇剧本（60集完稿）` 即可一次发完 60 集（2026-09 实测通过，`chapter_number=60`）。

红果在该档位**集数发满配额**（40 或 60）时，平台**自动把整本提交「剧本评估」**：
- 判据（三选一即可确认，务必交叉验证）：① 工作台「最近 30 天申请签约剧本」计数 +1；② 管理页按钮由「申请评估」变「查看评估」、状态文案变「剧本评估中」；③ `script/detail` 的 `can_edit` 变 `false`、`script_sign_status` 变化（实测 1 → 2 或 3）。
- 含义：**配额集数就是该档位的终态**，发满即闭环；再手动点「申请评估」是多余动作。锁定也不是脚本 bug。
- 反过来说：**没满配额就想解锁/避免锁定 → 发到配额上限之前停下**。

**⚠️ 这个自动动作不是立即发生的（实测重要修正）**：刚发满后的 10-20 分钟内，`can_edit` 仍可能是 `true`、`script_sign_status` 仍是 `1`、管理页仍显示「可申请评估」。
**它依赖机审队列先出队**（`safe_status` 全转 1）才触发——实测 60 集案例：18:21 发满 → 18:29 机审全通过 → 同一时刻 `can_edit` 已变 `false`、`word_count` 已回填。
所以：**不要在发完后立刻下结论说"平台没自动提交、需要手动点"** —— 先等机审回填，再复查一次；若机审已全通过而状态仍未变，才如实报告"未自动提交"。

### 5b. 单集正文可以写很长，不存在截断

- 编辑器是 ProseMirror `contenteditable`，**无 `maxlength` 属性**；发布走 `chapter/publish` 接口，无前端长度校验。
- 实测：单集 809-1733 字（平均 990）全部完整收录，`script/detail` 的 `word_count=59287` vs 本地 59,452，偏差仅 0.3%（平台统计口径差异）。
- 所以"每集篇幅充实"这类需求可以直接满足，不必压到 500-800。发布前可用 `check_episodes.py` 打开区间上限做自检。

### 5c. `ep_config.json` 的 `series_index` 必须与载荷数组下标对应

`ep_publish.js` 用 `const SERIES = data.series[SI]` 取系列（`SI = CFG.series_index`）。
**单系列项目必须填 `0`**。误填 `1` 会在开跑的第一秒抛
`TypeError: Cannot read properties of undefined (reading 'episodes')` —— 这不是发布失败，是索引错。
自查：报这个错时先看 `series_index`，不要怀疑登录态或网络。


### 7. 题材 category_id 速查表（实测自 `get_category` 接口，共 28 类）

选题定完后，`create_script.js` 里的 `category` 必须**与下表名称逐字一致**，否则下拉匹配会退化到"包含匹配"而选错：

| id | 名称 | id | 名称 | id | 名称 | id | 名称 |
|---|---|---|---|---|---|---|---|
| 813 | 剧情 | 810 | 古风言情 | 1057 | 志怪 | 816 | 抗战谍战 |
| 812 | 都市日常 | 809 | 都市玄幻 | 814 | 青春 | 817 | 都市情感 |
| 823 | 家庭伦理 | 822 | 年代爱情 | 824 | 民国爱情 | 1029 | 历史古代 |
| 819 | 玄幻仙侠 | 818 | 悬疑推理 | 821 | 萌宝 | 1091 | 科幻 |
| 1090 | 奇幻脑洞 | 1031 | 宫斗宅斗 | 825 | 仙侠情缘 | 1028 | 都市种田 |
| 820 | 奇幻爱情 | 1055 | 战神 | 808 | 神医 | 1056 | 赘婿 |
| 1032 | 现言甜宠 | 815 | 现言虐恋 | 1030 | 大女主 | 811 | 都市脑洞 |

常见题材映射速查：
- 无脑狗血 / 豪门虐恋 / 打脸爽剧 → **815 现言虐恋**（女频）或 1030 大女主
- 亲情催泪 / 婆媳 / 遗物解密 → **823 家庭伦理**（女频）
- 都市职场 / 情感成长 → 817 都市情感
- 马甲战神 / 扮猪吃虎男频 → 1055 战神
- 带球跑 / 萌宝认亲 → 821 萌宝
- 重生复仇宅斗 → 1031 宫斗宅斗

### 8. `run_pub.sh` 的 `test` 模式只发一集（不是"区间被忽略"）

`ep_publish.js` 里：`const to = (MODE === 'test' ? EP_FROM : EP_TO)`。
所以 `./run_pub.sh 01 1 3 test` **只发第 1 集**（`EP_TO` 被丢弃），验证链路时这是预期行为，不要误判成区间参数没生效。
验证通过后换 `run` 模式跑全量：`./run_pub.sh 01 1 40 run`。

### 9. 把整套工具链搬到新项目：只需改 5 处

已在多个项目上验证——直接 `cp -r` 上一个项目的 `_投稿包/_tools` 与 `_chrome_profile` 到新项目，然后：

| 要改的文件 | 改什么 |
|---|---|
| `check_episodes.py` / `build_payload.py` / `build_zip.py` | 顶部 `BASE` 路径（`build_zip.py` 还要改 ZIP 名） |
| `create_script.js` | `PLAN['01']` 的 `dir` / `title` / `category` / `reader` |
| `ep_config.json` | `search_key`（剧名中的独特词，用于列表定位）/ `title`；`book_id` 创建后回填 |
| `run_diag.sh` / `verify_all.js` | `BOOK_ID` / `BOOKS` 数组 |
| `make_covers.py` | 整体重写（图源文件名与文案都不同） |

发布脚本是**幂等**的：`pubprogress_<key>.json` 的 `done` 数组会跳过已发集数，中断后直接重跑同一命令即续传。

> ⚠️ **已踩坑（2026-09-28 第四次搬运时踩到）**：
> 1. `build_zip.py` 的 `BASE` / ZIP 名**不要用 `sed` 或字符串 `replace` 批量改**——中文路径与 `r"..."` 原始字符串
>    组合时，replace 极易**静默不命中**（不报错、不提示），结果把新项目打成旧项目名字的包。
>    **正确做法：用 Write 整文件重写。** 同理适用于任何含中文路径的脚本。
> 2. **打包顺序**：`逐集反馈表.md`、`上传执行报告.md` 必须**先生成、后打包**，否则 ZIP 里会缺这两份文档。
>    推荐流程：`gen_docs.py` → 写执行报告 → 最后 `build_zip.py`。
> 3. 单独跑 `verify_all.js` 需手动 export `NODE_PATH` / `CHROME_PATH` / `PROFILE_DIR` / `SHOT_DIR` / `OUT_LOG`；
>    `run_diag.sh` 自带这些 ENV，日常复查优先用它。
> 4. 同一时刻**只能跑一个 Chrome 实例**（`_chrome_profile` 有单实例锁）。批量发布进行中不要去跑 diag/verify，
>    否则会抢占 profile；先等发布任务结束。
> 5. **创建剧本前先跑 dry-run 探测**：`./run_create.sh <KEY> 1` 只填表不提交，会在日志里回读全部字段
>    （`表单回读: {...}`），可先确认类别名是否 exact 匹配（如"玄幻仙侠"），再 `./run_create.sh <KEY> 0` 正式创建。
>    这一步能避免建错类别的本子，代价只有 1 分钟。
> 6. **剧本单集字数不达标时，用"增补脚本"补，不要重写整集**（实测省时约 5 倍）：
>    - 写 `extra.txt`，用 `=====集号=====` 分隔每集的增补段落（`【镜头】/【台词】/【动作神态】` 格式）；
>    - 写 `apply_extra.py`，按集号把段落插入该集"【结尾钩子】"之前；
>    - ⚠️ **判重 marker 会误跳过**：若用增补段落首行做去重标记，当原集正文里已有相同句子时会静默跳过
>      （实测第 59 集因"她把银子收好"已存在而被跳过）。第二轮补足时应改成**无条件插入**。
>    - 越界阈值参考：`800 <= 单集去空白字符数 <= 1750`；实测一轮增补后由均 638 提到 892，二轮提到 906 即达标。

### 10. 中文标题不要交给图像模型渲染

图像模型画汉字容易出错字。稳妥做法：图像模型只出**无字底图**（prompt 结尾固定加「画面中不要出现任何文字」），标题/副标/徽标全部用 Pillow 本地合成：

- 字体：`C:/Windows/Fonts/msyhbd.ttc`（思源/微软雅黑粗）、`msyh.ttc`（常规）、`simkai.ttf`（楷体）
- 常用组件：`fit_font()` 自动缩字号塞进画布宽、`rich_line()` 单行内多色分段（关键词标红）、`vgrad()` 上下渐变遮罩让文字压得住图、`badge()` 圆角徽标
- 输出统一 1080×1440（3:4 竖版），裁切用 `to_34(src, focus='top'|'center'|'bottom')`

### 11. 生成配图后一定要回看图

实测两次：图像模型会稳定地**不满足**某些构图要求（如"坐在长桌主位"实际画成"站在人群中"、"26 岁清瘦女性"画成"中年憔悴女性"）。
流程应是 **生成 → `Read` 回看 → 不符合设计意图就改 prompt 重生成一次**。按设计意图写清楚机位（"中景仰角突出主位""身形清瘦、二十六岁"）比堆形容词有效。

### 6. 题材/分类下拉：接口返回带后缀，页面显示不带

`GET /api/origin/cp/playlet/script/get_category/v:version/?aid=791322` 返回的 `name` 形如 `家庭伦理-短剧`，
但表单 `.arco-select-option` 的文本是 `家庭伦理`。匹配顺序写成：**精确 → 去后缀 → 包含**，
并把下拉里的全部选项打进日志（`note('下拉选项(N): ...')`），选错时一眼能看出。

### 批量提交脚本骨架（可复用）

```js
// 每条记录：取草稿 id → 导航编辑器 → 等编辑器挂载 → 设序号 → 粘贴内容 → 校验字数 → 提交 → 等成功弹窗 → 下一条
const iid = await 取草稿id(page, bookId);          // POST x/new  {book_id}  —— 通常是幂等的
await page.goto(editorUrl(iid), { waitUntil: 'domcontentloaded' });
const ok = await ensureEditor(page, tag);           // 轮询双条件：可编辑区 + 工具栏，超时则 reload 重试
await setSerial(page, n);                           // 设序号（必填）
await pasteBody(page, text);                        // 粘贴后回读校验，字数不符就抛错
await clickPublish(page);                           // 断言接口返回 code:0，而不是看 toast
await clickModalButton(page, '再写一集');            // 很多平台有这个续写快捷键
// 每完成一条 → 追加写进度文件 progress.json，支持断点续跑
```

要点：
- **进度文件必须逐条 flush**，任何一条失败都能从断点重跑。
- 收尾要**回查详情接口**核对总数、总字数、状态，而不是相信脚本自己的计数。
- 运行器（`.sh`）把 env 集中导出，**中文参数改用 `export VAR=值` 或写入配置文件**——一行命令里混着未 export 的中文变量很容易踩坑（不 export 时子进程读不到，会静默退回默认值）。

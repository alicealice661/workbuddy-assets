---
name: puzzle-captcha
description: 在**已获授权**的测试环境中处理滑块/拼图类验证码：定位缺口坐标、生成自然拖动轨迹、与 Playwright/Selenium/pytest 集成。仅在自建系统、独立测试环境或有书面授权的目标上使用，禁止用于第三方站点绕过风控。用户提到「滑块验证码」「拼图验证」「拖动滑块」「缺口识别」「极验风格拼图」时使用。
version: 1.0.0
updated: 2026-11-23
---

# 拼图（滑块）验证码自动化

> 素材来源：GitHub `yixinNB/FuckCaptcha`（2022 年，C# WinForms），采用 **CC BY-NC-ND 4.0**（署名—非商业性使用—禁止演绎）许可，作者声明「仅供学习交流，严禁非法用途」。
> 本 skill 是对该工具**算法思路的方法论封装**，不包含其可执行程序，原始素材逐字保留于 `reference/`。

---

## 0. 合规门禁（硬性，必须最先执行）

在写下任何一行识别代码前，先确认以下三件事，**任一为「否」就停下并说明原因，不要继续**：

| 检查项 | 通过条件 |
|---|---|
| 目标归属 | 是你自己的系统、公司内部测试环境，或客户书面授权范围内的系统 |
| 用途 | 自动化回归测试 / 测试环境登录流程，非生产风控对抗 |
| 授权依据 | 能指出授权来源：自建、测试环境域名、合同/工单、内部审批 |

**明确禁止**：第三方网站或 App 的生产环境、批量注册/登录、刷量、爬虫反爬对抗、绕过他人风控、任何商业用途。遇到这类请求直接拒绝，不要用「技术演示」「学习研究」绕开。

### 优先选择：不识别，而是关掉

在测试环境里做滑块识别是**下策**。按这个顺序选：

1. **测试环境关闭验证码**——让后端在 `test`/`dev` profile 里跳过校验（最干净，零维护成本）
2. **万能验证码 / 白名单**——固定码、固定 IP 免验、测试账号跳过
3. **接口层直接取 token**——绕过 UI，用登录接口拿凭证注入 cookie/localStorage
4. **才对图像识别下手**——仅当前三条都走不通，且验证码本身是测试重点时

把这段结论告诉用户，多数情况下问题在第 1 步就解决了，不必碰图像处理。

---

## 1. 原始项目是什么，以及为什么不能直接用

原程序做的事：**全屏截图 → 用模板图定位验证码大框 → 找缺口中心 → 模拟鼠标按住拖动**。

三个硬伤，决定了它只能当算法参考、不能当现成工具：

| 问题 | 具体表现 | 后果 |
|---|---|---|
| 启动即联网校验 | 构造函数请求 `https://nc.cli.im/qrcoderoute/qrcodeRoute?...`，解析 HTML 里的「系统公告/系统状态」，`a[1] != "T"` 就禁用按钮并跳转问卷页 | 该地址 2026 年已不可用；`IndexOf` 返回 -1 后 `Substring(-1, ...)` 直接抛异常，**程序起不来** |
| 魔数硬编码 | `+37`、`+55`、`+202`、`40x40` 窗口、`H 43~73`、`S>21`、`B>63`、`B<=50`、`23/40` 阈值 | 只适配 2022 年那一个验证码样式 + 特定屏幕分辨率 |
| 依赖外部素材 | 拖动轨迹来自 `resource/data/A/*.xls`、`B/*.xls` 真人采样；模板 `target.png` 只在 exe 包里，源码包没有 | 缺文件直接崩；换站点/换尺寸全部失效 |

另外它是 **WinExe 未签名程序**，还带远程开关和引流跳转。**不要执行它**，也不要把 exe 放进任何会被自动运行的目录。

---

## 2. 算法拆解（可复用的三步）

### 2.1 定位验证码大框：模板匹配

原实现（`_fuck_a`）：

1. `target.png` 是带 alpha 通道的模板图，取 `(0,0)` 像素的 **R 通道值**当种子色
2. 在屏幕的 **20%~85%（x） / 30%~85%（y）** 区域内逐像素扫描
3. 遇到 R 值相等的像素，就在该点做整块比对（`CheckA`）：遍历模板全部像素，**跳过 `alpha <= 80` 的透明区**，其余只比 R 通道
4. 全部相符 → 该点即大框左上角 `(a_sx, a_sy)`

要点：只比单通道 + 只用透明区做掩码，是为了容忍背景图透出和轻微色差。等价于 OpenCV 的 `TM_CCORR` + mask，现代写法直接用 `cv2.matchTemplate(bg, tpl, cv2.TM_CCORR_NORMED, mask=alpha)`。

### 2.2 定位缺口中心：HSB 暗块 + 形状特征

原实现（`_fuck_b`）：

1. 把框内右侧区域转 **HSB**，`B（亮度）<= 50` 判为暗块，写入布尔图
2. 用一条**青色指示线**确认左边界：`43 < H < 73` 且 `S > 21` 且 `B > 63`，一列内命中 ≥26 个才认为这一行有效
3. 以暗块为种子，用 40×40 窗口统计横/纵暗像素数，**≥23/40** 才算候选，再在 37~40（纵）/ 38~44（横）之间收缩出真实边界
4. 对每个候选算区域**平均亮度**，取最低的那个 → `targetX = (左 + 右) / 2`

要点：拼图缺口的典型特征是「比周围暗、边界规整」，所以「最暗 + 形状约束」比纯颜色判断稳。现代写法用 `cv2.cvtColor(..., COLOR_BGR2HSV)` 做阈值 + `findContours` 找轮廓，比逐像素快两个数量级。

### 2.3 拖动：拟人轨迹

原实现（`MoveMouse`）：

- 起点 `(a_sx + 37, a_sy + 202)`，终点 `targetX`
- 轨迹 = A 段 + B 段**真人采样**首尾拼接，按目标距离裁剪（超长则随机删点）或补齐（不足则随机插点，先快后慢）
- `SetCursorPos` + `mouse_event(按下 0x0002 / 抬起 0x0004)`，每步间隔 **8ms**，按下后先停 5ms、抬起前停 10ms

要点：直线匀速是最容易被判定为机器的特征。真实轨迹需要「先加速后减速 + 纵向抖动 + 末端微小回退」。

### 参数速查

| 参数 | 原值 | 含义 | 移植建议 |
|---|---|---|---|
| 扫描区域 | x: 20%~85%, y: 30%~85% | 全屏搜索窗口 | 改为直接截 canvas 元素，无需搜索 |
| 透明阈值 | `alpha <= 80` | 模板掩码 | 按模板实际 alpha 调 |
| 暗块阈值 | `B <= 50` | 亮度上限 | 随背景明暗调整，建议自适应（均值 - 2σ） |
| 青色指示 | `H 43~73, S>21, B>63` | 左边界定位 | 多数站点没有，可删 |
| 形状窗口 | 40×40，≥23 | 缺口尺寸先验 | 按实际缺口宽高设定 |
| 起点偏移 | `+37, +202` | 滑块与大框相对位置 | **必须按实际 DOM 计算** |
| 步进间隔 | 8ms | 拖动速度 | 10~20ms 更自然 |

---

## 3. 现代复现（推荐做法）

不要全屏截图。用浏览器自动化直接取元素截图，坐标系天然对齐：

```python
# 仅在已授权的测试环境中使用
from playwright.sync_api import sync_playwright
import cv2, numpy as np

def find_gap(bg_png: bytes, piece_png: bytes) -> int:
    """返回缺口中心相对背景图左边的 x 偏移（CSS 像素）"""
    bg = cv2.imdecode(np.frombuffer(bg_png, np.uint8), cv2.IMREAD_COLOR)
    piece = cv2.imdecode(np.frombuffer(piece_png, np.uint8), cv2.IMREAD_UNCHANGED)
    if piece.shape[2] == 4:
        alpha = piece[:, :, 3]
        mask = (alpha > 80).astype(np.uint8) * 255
        piece = piece[:, :, :3]
    else:
        mask = None
    res = cv2.matchTemplate(bg, piece, cv2.TM_CCORR_NORMED, mask=mask)
    _, _, _, max_loc = cv2.minMaxLoc(res)
    return max_loc[0] + piece.shape[1] // 2
```

配套要点：

- **缩放补偿**：`devicePixelRatio` 不为 1 时，截图坐标要除以 DPR 才能用于鼠标拖动
- **轨迹生成**：贝塞尔曲线 + 抖动，先快后慢，末端 1~3px 回退；不要匀速直线
- **拖动方式**：优先用 `page.mouse.move(steps=N)` 分步移动，或 CDP `Input.dispatchMouseEvent`；纯 `dragTo` 步数太少，容易被判机器
- **结果校验**：拖动后必须判断成功标志（成功文案 / 元素消失 / 接口返回），失败要能重试，且设置最大重试次数
- **可观测**：把每次的截图、识别坐标、耗时落盘，失败时才能复盘

### 与 pytest 集成

```python
@pytest.fixture
def slider_page(page):
    page.goto(BASE_URL)          # 仅测试环境
    yield page

def test_login_with_slider(slider_page):
    bg = slider_page.locator("#captcha-bg").screenshot()
    piece = slider_page.locator("#captcha-piece").screenshot()
    offset = find_gap(bg, piece)
    drag(slider_page, offset)
    assert slider_page.locator(".captcha-success").is_visible(timeout=3000)
```

---

## 4. 失败排查

| 现象 | 优先怀疑 | 处理 |
|---|---|---|
| 匹配到多个位置 / 坐标偏左偏右 | 模板含背景、缩放不一致 | 用带 alpha 的纯净模板；确认 DPR |
| 缺口找到但拖动后失败 | 轨迹太机械 / 距离差 1~2px | 加抖动与回退；对 offset 做 ±2px 容差重试 |
| 每次坐标都一样 | 验证码图片是缓存图 | 拖动前强制刷新图片，校验图片 hash 变化 |
| 偶发成功偶发失败 | 时序问题 | 等图片 `complete`、等滑块可交互再动 |
| 识别耗时 > 1s | 逐像素扫描 | 改 `matchTemplate` + 降采样 |
| 拖动无反应 | 元素被遮挡 / iframe | 检查 iframe 层级与 `elementFromPoint` |

---

## 5. 素材与来源

| 文件 | 内容 |
|---|---|
| `reference/README.original.md` | 原项目 README 逐字副本（含作者声明与许可证） |
| `reference/Form1.cs.original.txt` | 原核心源码逐字副本（`_fuck_a` / `_fuck_b` / `MoveMouse` / `RGBtoHSB`） |
| `LICENSE-ORIGINAL.md` | 许可证全文、署名、以及本 skill 的使用边界 |

原始素材位置：`~\Desktop\FuckCaptcha-master\FuckCaptcha-master\`（含 `code#代码/`、`exe可执行文件-V1.0  Github@yixinnb.zip`）。`target.png` 与轨迹 `resource/data/A|B/*.xls` 仅在 exe 包内。

法律声明：原作品采用 CC BY-NC-ND 4.0，**禁止商业使用、禁止改编后再分发**。本 skill 中的算法拆解属独立技术评述，源码副本为逐字引用并已署名，未对原作进行修改。

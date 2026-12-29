---
name: python-docx-chinese-manual
description: 用 python-docx 离线生成中文技术手册 / 培训教材 / 交付文档（.docx）——提供可直接复用的样式与工具函数骨架（代码块、提示条、自动编号插图、表格），并重点解决"中文正文里混入 ASCII 双引号导致 SyntaxError"这个高频坑（含批量检测与修复脚本）。当用户要求把大量 Markdown 素材整理成一本带目录、配图、表格的 Word 手册，且环境不方便联网装 pandoc 时使用。
agent_created: true
---

# 用 python-docx 生成中文技术手册

## 适用场景

- 手上有一堆 Markdown 素材（排错记录、配置清单、实测截图），要合成**一本** Word 手册
- 环境内网 / 离线，`pandoc`、`html-to-docx` 之类装不上 —— python-docx 是唯一稳的路
- 需要中文排版：黑体标题、宋体正文、代码块灰底、提示条、表格带表头底色、插图自动编号

## 一、先确认 python-docx 可用

```bash
python -c "import docx; print(docx.__version__)"
```

系统 Python 通常已装（本机用 `~\AppData\Local\Programs\Python\Python312\python.exe`）。
**不要**在生产环境里跑 `pip install` 污染全局；离线环境优先复用已有的 python-docx。

## 二、⚠️ 最大的坑：中文正文里的 ASCII 双引号

**症状**（最容易被误判成"文件损坏"）：

```
SyntaxError: unterminated string literal (detected at line NNN)
SyntaxError: invalid syntax. Perhaps you forgot a comma?
SyntaxError: invalid character '，' (U+FF0C)
```

**根因**：写中文时手顺敲了 **ASCII 的 `"`** 当引号用，例如

```python
add_note("这句话里用了"强调"两个字")          # ← 中间那对引号会提前结束字符串
add_tip("看到"端口都起来了但最后失败了"，第一反应是...")
```

中文全角引号 `“ ”` / 日式直角引号 `「 」` 在 Python 字符串里是**普通字符**，完全安全。
只有 **ASCII `"`** 才会截断字符串。

**规避方式（写作时）**：中文语境里的引号**一律用 `「」` 或 `“”`**，只有 Python 语法边界才用 ASCII `"`。

### 已经写坏了？两步批量修

**第 0 步：先扫出所有疑点。** 统计每行 ASCII `"` 的个数，奇数行基本就是坏的（跳过三引号行与注释行）：

```python
lines = open(SRC, encoding='utf-8').read().split('\n')
for i, l in enumerate(lines, 1):
    if '"""' in l or l.lstrip().startswith('#'):
        continue
    if l.count('"') % 2 == 1:
        print(i, l[:130])
```

**第 1 步：dry-run 出所有「汉字 + `"` + 内容 + `"`」的片段，人工过一眼再替换。**

```python
import re
pat = re.compile(r'([\u4e00-\u9fff])"([^"\n,+]{1,60})"')   # 排除含 , 和 + 的内容，避免误伤
for m in pat.finditer(src):
    print(src[:m.start()].count('\n') + 1, '|', m.group(0))
```

替换（把误用的引号对换成全角）：

```python
new, cnt = pat.subn(lambda m: m.group(1) + '\u201c' + m.group(2) + '\u201d', src)
```

> **为什么排除 `,` 和 `+`**：`["表头A", "表头B"]`、`"第一句" + var + "第二句"`
> 这类**合法**的 Python 代码里也存在 `Han"..."` 的形状（`A", "表`），
> 不排除就会把正常代码改坏。

**第 2 步：剩下的靠迭代编译逼出来。** 上面两步能修掉 ~95%，
剩下的（如 `upstream "wx-nacos" in`、`<meta charset="utf-8">`）引号前不是汉字，正则覆盖不到，
用「编译 → 读错误行 → 修一行」循环收尾：

```python
import py_compile, re
try:
    py_compile.compile(SRC, doraise=True); print('OK')
except py_compile.PyCompileError as e:
    print('ERR line', re.search(r'line (\d+)', str(e)).group(1))
```

三引号代码块（`add_code("""...""")`）里出现 `"` 是安全的，只要不出现连续三个 `"`；
但块尾如果正好是 `"`，写成 `\"""` 更保险。

## 三、可复用的骨架

**样式与工具函数**（照抄即可）：

```python
import os, sys
from docx import Document
from docx.shared import Pt, RGBColor, Cm, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

OUT = r"...\手册.docx"
if len(sys.argv) > 1:            # ← 支持命令行覆盖输出路径，方便绕开 Word 文件锁
    OUT = sys.argv[1]

doc = Document()
normal = doc.styles["Normal"]
normal.font.name = "宋体"; normal.font.size = Pt(10.5)
normal._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")     # ← 中文字体必须设 eastAsia

def set_heading_font(style_name, size, color):
    st = doc.styles[style_name]
    st.font.name = "黑体"; st.font.size = Pt(size)
    st.font.color.rgb = RGBColor(*color)
    st._element.rPr.rFonts.set(qn("w:eastAsia"), "黑体")
for nm, sz, col in [("Heading 1", 16, (0x1F,0x4E,0x79)),
                    ("Heading 2", 13, (0x1F,0x4E,0x79)),
                    ("Heading 3", 11.5, (0x1F,0x4E,0x79))]:
    set_heading_font(nm, sz, col)

def shade_paragraph(p, fill="EEF3F8"):        # 段落底色（提示条、代码块）
    pPr = p._p.get_or_add_pPr(); shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), fill)
    pPr.append(shd)

def shade_cell(cell, fill="EEF3F8"):          # 单元格底色（表头）
    tcPr = cell._tc.get_or_add_tcPr(); shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), fill)
    tcPr.append(shd)

def add_code(text):                            # 灰底等宽代码块
    p = doc.add_paragraph(); run = p.add_run(text)
    run.font.name = "Courier New"; run.font.size = Pt(8.5)
    run._element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    p.paragraph_format.left_indent = Cm(0.4)
    shade_paragraph(p, "F4F4F4")

def add_tip(text):                             # 红字避坑提示
    p = doc.add_paragraph(); run = p.add_run("避坑提示：" + text)
    run.font.size = Pt(9.5); run.font.color.rgb = RGBColor(0xC0,0x00,0x00)
    p.paragraph_format.left_indent = Cm(0.4); shade_paragraph(p, "FFF4E5")

IMG_NO = [0]
def add_picture(image_name, caption=None):     # 插图 + 自动编号「图N 说明」
    path = os.path.join(IMG_DIR, image_name)
    if not os.path.exists(path):
        add_placeholder(f"缺失图片：{image_name}"); return
    IMG_NO[0] += 1
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(path, width=Inches(5.6))
    cp = doc.add_paragraph(); cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = cp.add_run("图%d %s" % (IMG_NO[0], caption or image_name))
    r.font.size = Pt(8.5); r.font.color.rgb = RGBColor(0x66,0x66,0x66)
```

**几个省事的设计**：

- `add_picture` 内部维护 `IMG_NO` → 图号全自动，插删图不用手工重排
- 图片不存在时**降级为占位段落**而不是抛异常 → 素材没到位也能先出稿
- `add_table` 表头用 `DCE6F1` 底色 + 加粗，正文 9pt（表格字号比正文小一档更好看）
- 页脚用 `IMG_NO[0]` 回填总图数，避免"封面写 38 张、实际 36 张"这种不一致

## 四、生成后必做结构校验

```python
from docx import Document
d = Document(OUT)
h1 = [p.text for p in d.paragraphs if p.style.name == 'Heading 1']
print('H1=%d 图片=%d 表格=%d 字数=%d' % (
    len(h1), len(d.inline_shapes), len(d.tables),
    sum(len(p.text) for p in d.paragraphs)))
for t in h1: print('  ', t)          # 逐条核对目录与正文章节是否对得上
```

顺手核对**表格行列数与预期一致**（例如"21 条坑"应该是 4 个表共 21 行数据，不含表头）：

```python
for i, t in enumerate(d.tables, 1):
    print('表%-2d %d行 x %d列 | %s' % (i, len(t.rows), len(t.columns), t.rows[0].cells[0].text[:30]))
```

## 五、其他实践要点

| 要点 | 做法 |
|---|---|
| **Word 文件被占用导致保存失败** | 脚本支持 `argv[1]` 覆盖输出路径；或提示用户关闭预览后再生成 |
| **版本迭代** | 输出带版本号的文件名（`xxx_v1.0.docx`），不要覆盖上一版；v0.x 中间稿可删 |
| **章节重排 vs 原地扩写** | 内容量翻倍时果断重排（顺序即学习顺序）；原地扩写只会让某一章畸形膨胀 |
| **长脚本一次写完再编译** | 1000 行脚本靠正则修引号比来回改快；先 `py_compile` 再运行，别直接跑 |
| **中文破折号/引号混用** | 统一用 `「」`（技术术语）+ `——`（解释），视觉最干净 |
| **敏感信息** | 内部教材可写实际口令，但必须在附录单独出一张「凭据表」并标注"正式环境必须更换"，同时**避免在截图里出现明文密码** |

### 5.1 字体指定：全篇统一宋体 / 黑体，与「主题字体」暗坑（2026-10-16 实战）

要求「整份 docx 用宋体」时，**只改 `style.font.name` 不够** —— python-docx 默认模板的
Heading 1/2/3 样式、以及表格样式（Table Grid）的**条件格式 `tblStylePr`**（firstRow/firstCol/
band1... ，实测 105 处）里，`w:rFonts` 都带主题字体属性：

```xml
<w:rFonts w:asciiTheme="majorHAnsi" w:eastAsiaTheme="majorEastAsia"
          w:hAnsiTheme="majorHAnsi" w:cstheme="majorBidi"/>
```

部分 Word 版本会**优先按主题渲染**（西文 Calibri/等线、中文等线 Light），把你显式设的
「宋体」盖掉；此时打开文档看到的不是宋体。**修法是删掉这 4 个主题属性**，且必须
**遍历整棵样式树**（含 `docDefaults` 与 `tblStylePr` 内部）：

```python
from docx.oxml.ns import qn

def _strip_theme_fonts(rpr):
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        return
    for attr in ("asciiTheme", "eastAsiaTheme", "hAnsiTheme", "cstheme"):
        k = qn("w:" + attr)
        if rf.get(k) is not None:
            del rf.attrib[k]

# 关键：整棵样式树一次性清理（docDefaults + 各段落/字符样式 + 表格条件格式）
for rpr in doc.styles.element.iter(qn("w:rPr")):
    _strip_theme_fonts(rpr)
```

配套三点：

1. **标题要显式加粗**：宋体无原生粗体变体，`st.font.bold = True`（Word 合成加粗）才能
   保住标题层级；否则改宋体后 H1/H2/H3 与正文视觉齐平。
2. **代码块保留等宽**（Consolas + `eastAsia=宋体`）—— 全改宋体命令行/代码会错位，中文
   仍走宋体，视觉统一。
3. **交付前自检**（读 XML，不看表面）：

```python
import zipfile, re
x = zipfile.ZipFile(docx_path).read("word/styles.xml").decode("utf-8")
r = zipfile.ZipFile(docx_path).read("word/document.xml").decode("utf-8")
assert not re.search(r'w:(ascii|eastAsia|hAnsi|cstheme)Theme=', x)  # 主题字体残留=0
assert "黑体" not in x and "黑体" not in r
# 再逐样式打印 rFonts，确认 Normal/Heading1-3 均为 w:eastAsia="宋体"
```

## 六、增量修订：给已定稿的手册打补丁（出 vX.Y）

用户拿着 v1.0 提「这里再补一节」时，**不要重写脚本，在原文改动点做增量补丁**，然后跑全文一致性检查。

### 6.1 必查的 5 处「条数 / 编号」联动点

中文手册最容易出丑的地方不是内容，是**前后数字打架**。改了内容条数后，下面 5 处必须一起改：

| # | 联动点 | 例子（实测踩过的） |
|---|---|---|
| 1 | 章标题里的条数 | `第 15 章 全流程踩坑记录（21 条）` → `（22 条）` |
| 2 | 小节标题里的条数 | `15.2 中间件层（5 条）` → `（6 条）` |
| 3 | **目录里的条数** | 目录是手写字符串数组，**极易漏改** —— 一次就漏了两处 |
| 4 | 正文里的汇总句 | `本次 21 个坑能全部定位到根因` → `22 个` |
| 5 | 版本记录表 + 封面 / 页脚 + 脚本 docstring | 版本号 `v1.0` → `v1.1`，散在 3~4 处 |

**口诀：改一个数字，就全文 grep 一遍旧数字**：

```bash
grep -n "21 条\|19 条\|v1\.0" generate_docx.py
```

剩下的命中必须是「历史记录」（如 docstring 里描述 v1.0 那一版干了什么、版本记录表里 v1.0 那一行），**不能是当前状态的描述**。

### 6.1.1 换标题或增删小节：必查的 9 类同步点

2026-09-28 实测：把副标题「智慧后勤 · 绿智食堂「现场接入网关」…」改为「智慧后勤「现场接入网关」…」，
同时新增一节、把原 1.4 顺延为 1.5 —— 一共触发 **12 处编辑**，归成 9 类：

| # | 同步点 | 说明 |
|---|---|---|
| 1 | 封面副标题 | `sp.add_run("...")` |
| 2 | 封面版本号 | 须与页脚、版本记录表三处一致 |
| 3 | **目录数组里的条目** | 手写字符串列表，改编号时**最容易漏**（1.4→1.5 两处） |
| 4 | 章标题 / 小节标题本身 | `add_heading(...)` |
| 5 | 正文里的同义表述 | 口径变了，正文里「食堂场景的网关」这类说法要同步 |
| 6 | 原小节的顺延编号 | `1.4 xxx` → `1.5 xxx`，标题 + 目录各一处 |
| 7 | 版本记录表加新行 | 写清本版改了什么，便于回溯 |
| 8 | 页脚版本号 | 别漏（有的模板把这句放在页脚辅助函数里） |
| 9 | docstring + `OUT` 路径 | 输出到**新文件名**，不覆盖旧版（旧版可能被 Word 占着锁） |

**改「限定词 / 范围」类标题时，别只改标题。** 正文里若还写着旧范围，会和标题打架。正确做法是把旧范围
**降级为「本次实测场景」**，再补一句指向新范围：

> 旧：工控机是**食堂场景**的「现场设备接入网关」
> 新：工控机是**智慧后勤**的「现场设备接入网关」……本次实测场景是绿智食堂，其余业务域共用同一套框架（见 1.4）

这样既保住了实测事实，又让口径统一。

**改完必须 grep 旧词，逐条判断「该留的」与「该改的」**：

```bash
grep -n "绿智食堂" generate_docx_v1.py    # 命中 5 处，全部为有意保留
```

命中不等于错。**判定标准：描述「当前范围」的必须改；描述「历史」或「具体实测样本」的应当留。**

### 6.2 落地步骤

1. 沿用同一脚本，输出路径改成新版本号（`v1.0` → `v1.1`）
2. Edit 逐个锚点改，**每次 Edit 只碰一处**，不要并行编辑同一文件
3. `py_compile` → 运行 → 校验（见第四节）
4. 校验时**比对上一版的结构计数**，新增内容应精确体现在计数差上：

   | 指标 | v1.0 | v1.1 | 差 | 对应新增 |
   |---|---|---|---|---|
   | H2 | 45 | 46 | +1 | 新增 11.4 节 |
   | 表 | 35 | 36 | +1 | 新增表 11-1 |
   | 图 | 36 | 36 | 0 | 未加图（符合预期） |

   —— **差值和预期不符，就是插错位置或漏插**，比人眼翻页可靠得多
5. 关键锚点用脚本断言标题原文、新增表格里的关键字

### 6.3 新增整章：重编号 + 避开并行 Edit 竞态（2026-09-28 实战）

给手册**插入一整章**（如「第 15 章」）会连锁影响 5 类编号，必须一次改干净：

| # | 类 | 例子 | 本次数量 |
|---|---|---|---|
| 1 | 章标题 | `add_heading("第 15 章 …"` → 第 16 章 | 6 处 |
| 2 | 小节号 | `add_heading("15.1 …"` → `16.1` | 9 处 |
| 3 | 表号 | `caption="表 15-1 …"` → `表 16-1` | 7 处 |
| 4 | **目录数组** | 手写字符串列表 | 7 行 |
| 5 | 交叉引用 | `（见第 20 章）` → `（见第 21 章）` | 4 处 |

**铁律一：替换必须「从大到小」。** 先 `18→19`，再 `17→18`，最后 `15→16`。
顺序反了会把刚改好的编号**二次顺延**（`17→18` 之后再跑 `18→19`，刚改的 18 又变 19）。

**铁律二：别用裸 `sed`，用脚本 + 命中数校验。** 每条规则声明期望命中数，不符就**不写盘**：

```python
RULES = [("表 18-", "表 19-", 1), ("表 17-", "表 18-", 1), ("（见第 20 章）", "（见第 21 章）", 3)]
bad = sum(1 for a, b, n in RULES if s.count(a) != n)
for a, b, n in RULES: s = s.replace(a, b)
if bad: sys.exit("有规则未按期望命中，未写盘")
```

裸 `sed` 命中 0 处时**静默通过**，你根本不知道漏了 —— 而漏一处编号，读者就会翻到空页。

**⚠️ 铁律三：同一文件的多个改动，不要并行发 Edit（本次真实踩坑）。**
同一轮里并行发两个 Edit 到同一文件，两者都基于**同一份旧内容**各算各的，**后写盘的会覆盖先写的** ——
结果是一个 Edit 静默消失（工具仍返回 "Successfully edited"，极具迷惑性）。
本次封面口径改动就是这样丢的，直到 grep 复核才发现。
**对策：串行发 Edit，或把多条改动合并进一个脚本一次执行。**

**新章插入后仍需同步的**：目录数组、后续所有章的表号 / 小节号 / 交叉引用、版本记录新行、
封面与页脚的「五篇 N 章」和图数、`OUT` 路径、docstring。

**⚠️ 但只「追加子节」时不必重编号 —— 别过度施工。** 本次 v1.4→v1.5 是在第 15 章末尾追加
`15.8` 一节：章号、前面所有小节号、已有表号**全都不动**，只需新表续编号（`表 15-6` 之后接
`表 15-7`）。判断口诀：

| 动的是 | 要查的编号 |
|---|---|
| **整章**（插入 / 删除 / 调序） | 章标题、小节号、表号、目录数组、交叉引用 —— 5 类全查，且**从大到小**替换 |
| **末节追加**（章结构不变） | 只查**新表号是否续上**（+ 目录若列了子节才改目录） |

这类「末节追加」的改版，一次脚本串行做完最省事（本次 12 处：docstring / `OUT` / 封面版本 /
封面时间范围 / 章首口径 tip / 小节标题 / 新节正文 / 附录标题 + 说明 + 新行 / 版本记录 / 页脚），
比逐个 Edit 更快、也不会撞上铁律三的覆盖问题。

**插入位置的锚点写法**（比行号可靠）：

```python
R('''# ==================== 第四篇 ====================
doc.add_page_break()''', '''<新章全部代码>

# ==================== 第四篇 ====================
doc.add_page_break()''', "插入第15章")
```

### 6.3.1 更低成本的替代：**同章内前插小节**（优先考虑它）

如果新内容与某章的**读者任务连续**，就把它做成**该章的新小节**，只顺延章内小节号 ——
**章号不变，全篇零重编号**：

- 本次实战：第 3 章《前置检查与环境准备》→《**开箱、首次接入与环境准备**》，
  新增 3.1~3.5（开箱接线 / 查 IP / 首次 SSH / 改密码 / 换 yum 源），
  原 3.1~3.5 顺延为 **3.6~3.10**
- 波及面：**只有 5 个小节号**（从大到小替换 `3.5→3.10` → `3.4→3.9` → … → `3.1→3.6`）
- 对比「新增整章」的 5 类 30+ 处：**成本差一个数量级**

满足这三条就选它：

1. 新内容与某章读者任务**连续**（"上机第一件事"前面就该有"怎么开机连上"）
2. 该章的表/图号是**章内编号**（`表 3-1`、`表 3-2`），新增不会撞到别章
3. **没有跨章引用该章的旧小节号** —— 顺延前先查：

```bash
grep -n "第 3 章\|（见 3\.\|见 3\.[0-9]" generate.py   # 交叉引用
grep -no "3\.[1-9][^0-9]" generate.py                   # 形态扫描（小心 13.3 / 3.2.0 误判）
```

**顺延时只替换整条 heading 字符串**（`doc.add_heading("3.1 上机第一件事：五条前置检查", level=2)`），
不要用 `3.1` 这种裸编号 —— 正文里的 `3.2.0`、`13.3` 会被误伤。

### 6.3.2 新增配图的两个静默坑

```bash
# 生成脚本正常会打印，用它对账封面手写的图数
SAVED: ...\手册_v1.7.docx
SIZE: 13923956 bytes
IMAGES_EMBEDDED: 43          # ← 与「37 + 新增 6」对齐才算过
```

- **图数要手工同步到封面**：`IMG_NO` 是运行时自增，但封面「43 张图」是**手写字符串**，
  改完图必须回改封面那句（本次改了 `37 张图` → `43 张图`）。
- **`add_picture` 找不到文件时是静默降级的**：只走 `add_placeholder("缺失图片：…")`，
  正文照常生成、不报错 —— 很容易漏。所以：图先 `cp` 进 `IMG_DIR`，文件名建议
  `v1_<章号>_<语义>.png`（如 `v1_03_openbox_ports.jpg`）；生成后核对 `IMAGES_EMBEDDED`
  与预期数是否一致，再看一眼文档里有没有「缺失图片」字样。

### 6.4 已知坑：正文 / 表格不解析 markdown 行内标记

用 `add_run("...**加粗**...")` 直接写的文字，`**` 和反引号会**原样显示**出来。python-docx 没有 markdown 渲染器。

**最佳解法不是去掉标记，而是在 `doc.save()` 前统一后处理一遍** —— 把标记拆成带样式的多个 `run`。这样上百处调用点一个都不用改，还保住了强调语义。

```python
import re, copy
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

_MD_RE = re.compile(r"(\*\*.+?\*\*|`[^`]+?`)")

def _parse_md(text, bold=False, mono=False):
    """递归展开成 [(文本, 粗体, 等宽)] —— 必须递归，见坑 1"""
    segs = _MD_RE.split(text)
    if len(segs) == 1:
        return [(text, bold, mono)] if text else []
    out = []
    for seg in segs:
        if not seg:
            continue
        if seg.startswith("**") and seg.endswith("**") and len(seg) > 4:
            out += _parse_md(seg[2:-2], True, mono)
        elif seg.startswith("`") and seg.endswith("`") and len(seg) > 2:
            out += _parse_md(seg[1:-1], bold, True)
        else:
            out += _parse_md(seg, bold, mono)
    return out

def _is_code_para(p):                      # 代码块段落整个跳过，见坑 2
    rs = p.runs
    return bool(rs) and all(r.font.name == "Courier New" for r in rs)

def _set_run_text(el, text):               # 保留 rPr，只换文字
    for ch in list(el):
        if ch.tag != qn("w:rPr"):
            el.remove(ch)
    t = OxmlElement("w:t"); t.set(qn("xml:space"), "preserve"); t.text = text
    el.append(t)

def _style_run(el, bold=False, mono=False):
    rPr = el.find(qn("w:rPr"))
    if rPr is None:
        rPr = OxmlElement("w:rPr"); el.insert(0, rPr)
    if bold:
        for tag in ("w:b", "w:bCs"):
            for e in rPr.findall(qn(tag)):
                rPr.remove(e)
        rPr.append(OxmlElement("w:b"))
    if mono:
        rf = rPr.find(qn("w:rFonts"))
        if rf is None:
            rf = OxmlElement("w:rFonts"); rPr.insert(0, rf)
        for a in ("w:ascii", "w:hAnsi"):
            rf.set(qn(a), "Consolas")
        rf.set(qn("w:eastAsia"), "宋体")

def _polish_para(p):
    if _is_code_para(p):
        return 0
    hits = 0
    for run in list(p.runs):
        txt = run.text
        if "**" not in txt and "`" not in txt:
            continue
        parts = _parse_md(txt)
        if len(parts) == 1 and parts[0][0] == txt and not parts[0][1] and not parts[0][2]:
            continue                       # 标记不配对，原样留（见坑 3）
        src = run._element; cur = src; first = True
        for seg, bold, mono in parts:
            if first:
                el = src; first = False
            else:
                el = copy.deepcopy(src); cur.addnext(el)
            _set_run_text(el, seg)
            if bold or mono:
                _style_run(el, bold=bold, mono=mono)
            cur = el
        hits += 1
    return hits

def polish_markdown(document):             # 保存前调用
    n = 0
    for p in document.paragraphs:
        n += _polish_para(p)
    for t in document.tables:
        for row in t.rows:
            for c in row.cells:
                for p in c.paragraphs:
                    n += _polish_para(p)
    return n
```

**三个必踩的坑：**

| # | 坑 | 症状 | 对策 |
|---|---|---|---|
| 1 | **嵌套标记不递归** | `**以 `docker version` 为准**` 只处理掉外层，内层反引号原样残留 | `_parse_md` 必须递归；实测加递归后残留反引号 32 → 0 |
| 2 | **代码块里的反引号被当标记吃掉** | shell 命令里的反引号被删，命令被改坏 | 判 `font.name == "Courier New"` 的段落整个跳过 |
| 3 | **glob 的 `**` 被误当粗体** | `BOOT-INF/classes/**/*.class` 被拆开 | 正则要求成对且非空；展开后若无样式变化就原样保留 |

**校验口径**：处理完统计残留标记数，合理的残留只有两类 —— 代码块内的、以及 glob 里的 `**`。除此之外应为 0。

**替代方案（更省事但丢语义）**：`re.sub(r'\*\*(.+?)\*\*', r'\1', s)` 直接把星号去掉。适合只求"别露标记"、不在乎强调的场景。

### 6.5 修正被推翻的旧结论：改版不只是「追加」（2026-09-28 实战）

打补丁时最容易只做加法 —— 加新节、加新条目。但**新证据推翻旧结论时，必须回改原文**，
否则手册里会同时躺着两条互相矛盾的说法，而读者只会看到先出现的那条。

实例：v1.5 把「某队列消费者数为 0」写成「链路上的实质断点」，
v1.6 实测复核为 1（那个 0 只是服务一次启动失败的瞬时态）。回改动作共 5 处：

| 改动点 | 做法 |
|---|---|
| 正文结论段 | **直接改写**，删掉错误断言 |
| 结论所在的表格行 | 同步改「判定」列（⚠ 部分 → ✅ 复核通过） |
| 旧版版本记录行 | **删掉**其中复述错误结论的措辞 —— 不能留着 |
| 新增版本行的措辞 | 明写「修正上一版把 X 判为 Y 的结论」，让读者知道改过什么 |
| 相关 note | 加一句「该结论已被 <证据> 推翻」+ 一句教训 |

**原则：错误的断言不能靠「新版盖旧版」解决，必须在原文里消失。**
校验时把「旧结论关键词」列成「应不存在」断言，命中即说明没改干净。

### 6.6 别在长段落里塞 `\n`：它不会换行，还会变成字面反斜杠

两个叠在一起的坑（2026-09-29 实战踩到）：

**坑一：python-docx 的段落内 `\n` 不渲染为换行。** `add_run("第一行\n第二行")`
不会产生两行 —— Word 需要 `<w:br/>`，而 `\n` 只是被塞进 `<w:t>` 里，显示时被吞掉或变成小方块。
想分条就老老实实用列表：

```python
# ✗ 指望换行 → 实际挤成一段
add_tip("定位方法：\n① 先看 A\n② 再看 B\n③ 最后看 C")

# ✓ 用 bullets
add_tip("定位方法：按下面三条依次查 ——")
add_bullets(["① 先看 A", "② 再看 B", "③ 最后看 C"])
```

**坑二：用 patch 脚本批量改文本时，r-string 里的 `\\n` 会写成字面反斜杠。**
`r'''...\\n...'''` 保留的是**两个字符** `\` `\` 和 `n`，写进目标源码后变成 `"\\n"` →
运行时输出可见的 `\n` 文本。要的是换行就写单个 `\n`（在 r-string 里即 `\n` 两个字符）。

**自检一行**：生成后扫一遍文档有没有字面反斜杠与标记残留 ——

```python
bs = [p.text[:60] for p in d.paragraphs if "\\n" in p.text or "\\t" in p.text]
print("反斜杠残留:", len(bs), bs[:2])   # 应为 0
```

**顺手记住**：只要内容超过两句，就用 `add_bullets` / `add_numbers`，
不要试图在一个 `add_tip` 字符串里靠 `\n` 排版。

## 七、整体风格迁移与结构性删章（2026-09-30 实战）

需求形态：手册已定稿，现在要**整本换人称/换风格**（如第三人称 → 第一人称傻瓜式），
或要**砍掉整篇章节**。这类改动不要靠人工逐段手改，也不要靠一次性大替换。

### 7.1 删整章：用「标题锚点 + 行区间」，别用长文本精确匹配

```python
def idx_of(lines, marker, start=0):
    for i in range(start, len(lines)):
        if marker in lines[i]:
            return i
    return -1

DEL = [(起始锚点, 结束锚点_不含), ...]        # 结束锚点找不到时删到文末
del_set = set()
for s_m, e_m in DEL:
    si = idx_of(lines, s_m)
    ei = idx_of(lines, e_m, si + 1)
    ...
```

**两个必须遵守的点**：

1. **锚点里不要带多余的引号或补全括号**。反向案例：用 `doc.add_heading("第 11 章 nginx"` 去匹配
   实际文本 `doc.add_heading("第 11 章 nginx（反向代理）", level=1)` —— `nginx"` 后面是 `（` 不是引号，
   匹配不到，脚本会**静默删到文末**。凡是 `doc.add_heading("...")` 形态的锚点，前缀写到参数开头就够。
2. **锚点要能区分正文与目录/变更记录**。目录里的 `"  第 15 章 数据链路：..."` 会先被匹配到，
   所以正文级锚点尽量带 `doc.add_heading("` 前缀，章节级锚点才用纯标题字。

**删完立刻做三件事**：① 干跑先打印每个待删区间（起止行号 + 行数）核对；
② 全量 grep 交叉引用（`见 X.Y` / `第 X 章` / `附录 X`）并修断链；
③ 顺延被删章节之后的篇号章号、小节号、附录字母，并同步目录块。

### 7.2 换风格：每批一个 PAIRS 脚本 + 唯一命中断言，全绿才写回

```python
PAIRS = [(r'''<原文逐字>''', r'''<改写后>'''), ...]
miss = []
for i, (o, n) in enumerate(PAIRS, 1):
    if src.count(o) != 1:
        miss.append((i, src.count(o), o.splitlines()[0][:70])); continue
    src = src.replace(o, n)
if miss:              # 任何一处不唯一 → 整体不写回
    print(miss); return
io.open(P, "w", encoding="utf-8").write(src)
```

- **分片并行但串行写回**：不同章节交给不同 subagent，各自只产出 `rewrite_passX.py`，
  **不允许它们改主脚本**；主代理按 A→B→C→D 顺序执行。这样既快又不会并发写坏同一文件。
- **反引号不要转义**。普通字符串里的 `` \` `` 不是合法转义，Python 会把反斜杠原样留下，
  于是搜索串变成 `\`` 而匹配失败。反引号直接写即可。
- **多行续行串的缩进必须逐字复制**（常见 40 空格 vs 44 空格之差）。
  拿不准就改用**单行短片段**，例如只匹配 `'"数据链路体检（第 15 章）：库表清单'`，
  而不是整行含缩进的列表元素。
- 给 subagent 的 brief 要写死：人称口径、允许保留「为什么」的白名单、禁止改动的清单
  （命令/端口/IP/配置键/数字）、以及「add_code 内部一律不动，只改 caption」。

### 7.3 验收三件套（缺一不可）

1. **结构对比**：H1/H2/H3 数、表数、正文字符数。精简类改版应当显著下降（本次 6.78 万 → 4.41 万）。
2. **技术数据差集**：把 IP、独立数字、**行内代码** token 化做多重集比对，
   `新版独有` 必须为 0（唯一允许的例外是页脚图数这类自动生成的值）。
   这一步能抓住「改说法时顺手改错了端口」。

   ⚠ **行内代码不能按反引号取**（2026-09-30 实测踩到）：`polish_markdown`
   把 `` `xxx` `` 渲染成等宽 run 时会**把反引号删掉**，导出的 docx 里反引号数量 = 0。
   所以用 `` `([^`\n]{3,60})` `` 这类正则去匹配，**命中数恒为 0，差集必然报告
   「独有 0 项」—— 是一条假阳性校验**（前几版都吃了这个亏，直到某次删章后
   「少了一堆命令却仍报 0」才露馅）。正确做法：按 **run 字体**取 token ——

   ```python
   def mono_tokens(path):
       d = Document(path); tok = collections.Counter()
       def scan(paras):
           for p in paras:
               for r in p.runs:
                   if "Consolas" in (r.font.name or "") and r.text.strip():
                       tok[r.text.strip()] += 1
       scan(d.paragraphs)
       for t in d.tables:                      # 表格 cell 别漏
           for row in t.rows:
               for c in row.cells:
                   scan(c.paragraphs)
       return tok
   ```

   改版后先看 `新版独有 == 0`（没引入新的命令/路径/键名），**再看 `旧版独有` 与
   `计数变化` 两项能否逐条对上是本次删掉的内容** —— 能对上才叫零副作用，
   只报一个 0 不算数。（顺带：先摸一遍文档里反引号数是否为 0，可自检校验器有没有失效。）

3. **目录 vs 一级标题逐条对齐**。注意目录首条通常就是「第一篇 …」，
   切片时用 `if s.startswith('第一篇') and out: break` 而非 `index()` 定位，否则抽出空列表。

**本次实测结果**：脚本 2471 → 1750 行；正文 6.78 万 → 4.41 万字符；
第一人称「我」0 → 214 处，破折号 98 → 1 处。等宽 token 种类 v3.1 498 → v3.2 476，
新版独有 0、旧版独有 22 项全部来自被删的加固篇（`pam_pwquality`、
`PermitRootLogin no`、`send_redirects` 等），逐条可解释。

## 八、什么时候别用这条路

- 需要复杂排版（分栏、页眉图片、交叉引用目录域）→ 用真正的 Word 模板或 pandoc
- 要生成的是 PPT / Excel → 走对应的专用 skill（pptx / sheet），不要用 python-docx 硬凑

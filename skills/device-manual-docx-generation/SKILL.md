---
name: device-manual-docx-generation
description: 依据设备界面截图与口头流程说明，生成图文并茂的设备操作手册 .docx（走 tencent-docx 全流水线）。当用户要求为某台设备/终端（晨检仪、留样柜、取盘机、计量秤、结算屏等）编写操作手册、使用说明、图文操作指引，并指定输出为 docx / 放到桌面某文件夹时使用。内含 Windows 下 html-to-docx 环境搭建、html-review 质量门禁不通过的修正要点、截图素材命名，以及图片排版规范（img 必带 width 属性、禁用 figure、成对图横向拼接）。
agent_created: true
---

# 设备图文操作手册（docx）生成

## 适用场景

用户给出「设备截图（多张，按界面顺序）+ 口头流程说明」，要求产出一份可交付的设备操作手册 .docx。
典型触发语：「XX设备操作手册，用docx，放到桌面操作手册文件夹」。

## 前置：环境（Windows，只在首次需要）

插件自带的 `scripts/wb/local/setup-html-to-docx.sh` 按 Linux `bin/python` 布局判断 venv，**在 Windows Git Bash 下会反复重建 venv 并失败**（输出停在 "Creating venv"）。不要依赖它，手动建：

```bash
export PATH="$HOME/.local/bin:$PATH"          # uv 通常已装在 ~/.local/bin/uv.exe
VENV="~/.workbuddy/binaries/python/envs/html-to-docx"
uv python install 3.12                        # 首次约 1.5 分钟
uv venv --python 3.12 "$VENV"
uv pip install --python "$VENV/Scripts/python.exe" --only-binary=:all: \
  -r "<plugin_root>/skills/html-to-docx/scripts/requirements.txt"
```

`<plugin_root>` = `~\.workbuddy\plugins\cache\workbuddy-builtin\tencent-docx\<版本号>`。
venv 建在 `.workbuddy\binaries\python\envs\` 下，符合隔离要求，**不要**在插件目录里自建 `.venv`。

## 执行流程

### 1. 素材归集

把用户给的截图复制到工作区 `assets/<设备拼音缩写>/`，按界面顺序重命名（`01_home.jpg`、`02_settings.jpg` …）。
微信临时目录的图片路径形如 `D:\Backup\Documents\xwechat_files\...\RWTemp\<日期>\<hash>\xxx.jpg`。

### 2. 走 tencent-docx 全流水线（不要自己写 python-docx）

```
Skill(tencent-docx) → Read <plugin_root>/skills/tdoc-orchestrator/SKILL.md
```

Stage 0：`entry_type = full_pipeline`（无文档 + 创作动词）。

```bash
# 建目录
mkdir -p output/<request_id>/{stage1,stage2/intermediate,stage2/images,stage3,working,trace}
# 解析输出路径（用户指定路径用 --user-path）
"<managed_python>" <plugin_root>/scripts/wb/local/resolve_output_docx_path.py \
  --workspace "<workspace>" --user-path "<用户指定.docx>"
```

- Stage 1：`agents/doc-writer.md` → 命中 `general-writer`（genre=general，Critic skip）。写 `stage1/final_draft.md`，图片用标准 Markdown `![说明](images/01_home.jpg)`。
- Stage 2：`agents/doc-formatter.md` → `design-token`（general → modern-minimal）→ `doc-typeset`（`templates/base.html` + `prompts/base.md`）→ `html-review`。把图片复制到 `stage2/images/`，HTML 里 `src="images/xx.jpg"`（相对路径，转换器按 `dirname(html)` 定位）。
- Stage 3：`agents/doc-converter.md` → 运行 html-to-docx（见下）。产出 .docx 后**必须立即 `present_files`**。

### 3. html-review 门禁（最容易卡住的一步）

```bash
cd <plugin_root>/skills/html-review
"<managed_python>" scripts/review_html.py --html <stage2 html> --genre general
```

首轮常见不通过项与修法：

| 编号 | 触发条件 | 修法 |
|------|----------|------|
| DT-03 | CSS 里出现裸 `margin/padding` 值（`0.5em`、`0.45em 0.7em` 等） | 在 `:root` 定义 `--spacing-xxs/xs/sm/md/lg/xl`，全部替换为 `var(--spacing-*)`。注意变量名别含 `2xs` 这类数字+字母组合 |
| DT-02 | `font-size` 裸字号 | 全部用 `var(--fs-*)` |
| DT-04 | `font-family` 直接写字体族 | 用 `var(--ff-*)` |
| TQ-03 | `<h2>` 后**紧接** `<h3>`（中间无正文） | 每个只有小节、没有导语的 h2 后补一段介绍性 `<p>` |
| TQ-04 | 出现 >1 个 `<h1>` | 文档标题只放封面，正文用 h2 起 |

门禁**只跑一次，不通过就定向改一次直接输出**，不复检循环。

### 4. 转换

```bash
cd <plugin_root>/skills/html-to-docx/scripts
PY="~/.workbuddy/binaries/python/envs/html-to-docx/Scripts/python.exe"
"$PY" -m html_to_docx convert <stage2 html> -o "<最终 .docx 路径>" --page-size A4
```

验证：`zipfile` 数一下 `word/media/` 里的图片数是否等于截图张数；文件体积应接近截图总大小。

## 手册内容组织（推荐骨架）

1. 封面（设备名 + 版本号 + 设备编号 + 客服电话）→ 用 `<section role="cover">` + `<section role="body" data-page-restart="1">`
2. 文档说明（设备信息表 + 统一验证密码）
3. 系统首页（界面区域说明表 + 状态标识表）
4. 设置与密码验证
5. 人员管理（列表 + 新增，字段必填标注）
6. 专项设置（按设备定，如手部识别三档）
7. 业务主流程（如上班打卡 / 下班打卡，按步骤条拆解）
8. 系统保护与退出（霸屏、退出登录）
9. 常见问题与处理建议（现象 / 可能原因 / 处理建议 三列表）
10. 附录（密码一览 + 关键路径速查）

写作纪律：h2 用「一、二、三」，h3 用「（一）（二）」，附录不带序号；每张图配 `<p class="fig">` 且 `img` 必带 `width` 属性（图 1、图 2…，见「图片排版」节）；提示类内容用 `<p class="note">` 且开头加 `&nbsp;&nbsp;`（左边框前导空格要求）。

## 关键约束（html→docx）

- 禁 `display:grid`、禁 `<dl>/<dt>/<dd>`，结构化内容一律 `<table>`（必须带 `<thead>`/`<tbody>`）。
- 封面每个块级元素各自写 `text-align: center`，不能靠父容器继承。
- 不放装饰性 `<hr>`（会变成满版横线）。
- **图片禁用 `<figure>`/`<figcaption>`，见下节。**

## 图片排版（踩坑最多，务必先读）

html4docx 是自研解析器（`site-packages/html4docx/h4d.py`），**不认 `<figure>`**，也不读 CSS 宽度。两个必踩的坑：

### 坑 1：图片尺寸爆炸到页面之外

`handle_img()` 的逻辑是：

```python
width = utils.unit_converter(utils.add_px(attrs["width"])) if "width" in attrs else None
self.run.add_picture(image, width, height)   # width=None 时用「原始像素 @ DPI」当尺寸
```

截图自带 72 DPI 元数据时，1706px 会被算成 **60.18 cm**（A4 页面才 21 cm），图直接溢出页面 3 倍。
**修法：每个 `<img>` 都要显式写 `width="<px>"` 属性**（按 96dpi，1cm ≈ 37.795px）。正文宽 = 页面宽 − 左右页边距（CLI 默认左右各 3.17cm，A4 正文宽 14.66cm）：

| 用途 | width 属性值 | 实际尺寸 |
|------|-------------|---------|
| 单张整行截图 | `460` | 12.17 cm |
| 横向拼接的对照图 | `520` | 13.76 cm |

### 坑 2：图片吞掉上一段正文，并把整段居中

`handle_img()` 会把图片追加进「当前段落」。html4docx 只在遇到它认识的块级标签（`p/div/h1-h6/li/table…`）时才新建段落，`<figure>` 不在其中 → 图片和图注被并入前一个 `<p>`，且该段落继承 `figure` 的 `text-align:center`，**导致导语正文被强制居中**。

一并还会出现多条 `<figcaption>` 连排（`…图 8　手背检测提示图 9　手心检测提示`）。

**修法：整体弃用 `<figure>`，改用带 class 的 `<p>`：**

```html
<!-- CSS -->
p.fig { margin: var(--spacing-block) 0; text-align: center; }
.figcap { font-size: var(--fs-small); color: var(--color-muted); }

<!-- 正文 -->
<p class="fig"><img src="images/01_home.jpg" width="460" alt="首页"><br>
  <span class="figcap">图 1　亮悦晨检仪首页</span></p>
```

`<br>` 负责让图注换到图片下方，段落 `text-align:center` 负责居中，`.figcap` 的小字灰色会正确映射到 run 属性（实测 sz=18 / #6B7280）。

### 成对截图：横向拼接，不要用表格并排

「手背/手心」「存入/取出」这类对照图，用 PIL 横向拼成一张再当单图插入，比用 `<table>` 并排可靠得多（无边框污染风险）：

```python
from PIL import Image, ImageOps
a, b = framed(Image.open("08_handback.jpg")), framed(Image.open("09_palm.jpg"))
GAP, BW = 24, 4
c = Image.new("RGB", (a.width+GAP+b.width+2*BW, max(a.height,b.height)+2*BW), (255,255,255))
c.paste(a, (BW, BW)); c.paste(b, (BW+a.width+GAP, BW))
c.save("08_09_pair.jpg", "JPEG", quality=92)
```

图注写成 `图 8、图 9　左：手背检测提示　右：手心检测提示`。

### 顺便：给截图加细边框

html4docx 丢弃 CSS `border`，截图纸边和白底页面糊在一起。在素材预处理阶段用 PIL 烧进去：
`ImageOps.expand(im.convert("RGB"), border=4, fill=(208,213,221))`（4px 在 12cm 显示宽度下约 0.28mm）。

### 转换后必须做的三项校验

```python
# 1) 尺寸：读 wp:extent，除以 360000 得 cm，全部应 ≤ 正文宽 14.66
# 2) 图文分离：有 <w:drawing> 的段落，其文字应只有图注，不含导语
# 3) 图注换行：图片段落内应有 1 个 <w:br/>
```

眼过一遍也很有用：机器上**没有 Word/LibreOffice 时**，用 Edge 无头模式把 stage2 的 HTML 打成 PDF，再用 PyMuPDF 渲染成 PNG 查看：
```bash
"/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe" --headless=new --disable-gpu \
  --no-pdf-header-footer --print-to-pdf="preview.pdf" "file:///<stage2 html 绝对路径>"
uv pip install --python "$VENV/Scripts/python.exe" --only-binary=:all: pymupdf
```
注意：浏览器与 Word 的 `autofit` 表格列宽算法不同，PDF 里窄列折行**不代表** Word 里也会折行（docx 里列宽是等分 pct，实测正常），别为此乱改表格。

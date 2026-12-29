---
name: remotion-ai-video-pipeline
description: 在 Windows 上用 Remotion 把 AI 生成的素材（文生图 / 图生视频）合成为带字幕、运镜、调色与合成环境音的成片。覆盖环境搭建（免 Chrome 下载用本机 Edge）、AI 素材水印清除（静帧 inpaint + 视频逐帧 inpaint 后重编码）、交叉溶解亮度塌陷修复、字幕排版避让、成片质检。当用户要求「做一段带氛围的短片 / 分镜视频 / 电影感短片」「把这段分镜做出来」「给口播/古风/产品短片配字幕和 BGM」，或需要把 AI 图与 AI 视频拼成一支完整 MP4 时使用。
agent_created: true
---

# Remotion × AI 素材 短片合成流水线（Windows）

适用：用户给一段**分镜脚本**（镜头号 + 时长 + 画面描述 + 字幕），要求产出成片。
已在 15s 古风短片（4 镜 / 4 句字幕 / 合成环境音）上完整跑通。

## 零、先跟用户确认三件事

1. **制作路线**（给成本，别自己拍板）：
   - 纯静帧 + 代码运镜：最省（只生成图），运动靠缓推 + 光效，**没有真实人物动作**
   - 混合：需要真实运动的镜头做图生视频，其余走静帧
   - 全动态视频：最贵最慢
   工具说明里写了单次消耗额度，**必须先把额度告诉用户再动手**。
2. **画幅**：16:9 横屏 / 9:16 竖屏 / 21:9。分镜里出现"远景""定格""电影柔光"时默认推 16:9。
3. **配音**：有没有人声。若用户只要字幕，就只做环境音，别自作主张加 TTS。

## 一、环境搭建（关键：绕开 Chrome 下载）

```bash
mkdir -p <proj>/src/compositions/<name> <proj>/public/assets <proj>/out
cd <proj> && npm init -y
npm i remotion@4.0.409 @remotion/cli@4.0.409 react@18.3.1 react-dom@18.3.1 \
  --registry=https://registry.npmmirror.com
npm i -D typescript@5.5.4 @types/react@18.3.3 @types/react-dom@18.3.0 \
  --registry=https://registry.npmmirror.com
```

**坑 1 — 不要等 Chrome Headless Shell 自动下载。** 国内限速下 5 分钟只下 19MB/102MB。
直接用本机 Edge 当渲染内核：

```bash
EDGE="C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
npx remotion still  src/index.ts <id> out/a.png --frame=60 --browser-executable="$EDGE"
npx remotion render src/index.ts <id> out/out.mp4 --browser-executable="$EDGE" --codec=h264 --crf=16
```

换成 Edge 后：单帧 ~15s，450 帧整片 ~1分20秒。

**坑 2 — `WMIC.exe 被安全策略拦截` 这条提示无害**，不影响出片，不要为此改方案。

**坑 3 — 素材文件名用 ASCII。** 生成工具默认吐出的是中文长名，先重命名为
`shot1.png / clip1.mp4 / grain.png / sfx_ambience.wav` 再进 `public/assets`。

**坑 4 — QA 不要靠"抽帧猜"。** 用 `npx remotion still --frame=N` 直接看任意帧，
比事后从成片里抽帧更准也更快。逐帧尺寸/时长/音轨用 ffmpeg 探（见下）。

Python 侧依赖（装到 managed venv，别污染全局）：

```bash
PY="~/.workbuddy/binaries/python/envs/default/Scripts/python.exe"
"$PY" -m pip install opencv-python-headless imageio-ffmpeg   # 默认源可用，别用清华源
```

`imageio-ffmpeg` 给一个便携 ffmpeg（含 libx264），用于重编码与探测；
**opencv 的 `VideoWriter` 用 `mp4v` 编出来的 mp4 Chrome 解不了，必须用 ffmpeg 编 H.264。**

## 二、素材生成与一致性

- **先出一张主镜头**（中景、能同时交代人物/环境/光线），再用它做 `image1` 参考
  **图生图**派生其余镜头（`input_fidelity: medium` 换景别、`high` 保质感），
  这样人物、服饰、色调才一致。分别独立生成必然穿帮。
- 图生视频：`image` 传首帧 + 运动 prompt，`enable_audio: false`（音频自己合成更可控）。
  prompt 里要**明确禁止**：剧烈晃动、手持抖动、快速运动、镜头旋转、面部扭曲、画面变亮。
- 产出规格实测：视频约 **1924×1076 @24fps，5.042s（121 帧）**。
  要做慢镜头就设 `playbackRate < 1`：`源帧数 / 目标渲染帧数` 就是上限。
  例：需要铺满 162 帧 → `r ≤ 121×30/24/162 ≈ 0.93`，取 0.92。

## 三、水印清除（AI 素材几乎必带，务必先查）

| 素材 | 实测水印位置 |
|---|---|
| **静帧** | 只有右下角一个 logo |
| **视频** | **左上角「AI生成」圆角标签 + 右下角 logo**（两处！） |

先抽首帧 + 扫暗部亮像素确认，**别只看图不看视频**。

### 静帧（`prep_assets.py`）

- **检测窗必须收窄到右下 10% 角。** 开到 32% 会把浅色皮肤/高光误判成水印，
  然后把面部内容糊到角落（实测踩过）。找不到就退回固定框 `(w-128, h-66, w-2, h-4)`。
- 填充用 **`cv2.inpaint(TELEA)`**，不要用"邻域克隆"（亮度纹理对不上，留下可见软边矩形），
  也不要用"上下边缘渐变插值"（参考行本身更暗时会填出一块偏黑硬边矩形）。
- inpaint 后**补回颗粒**（TELEA 输出过平滑，与周围胶片质感不搭）：
  估周围 70px 带的标准差 `sigma`，叠加 `N(0, 0.45σ)`，用高斯羽化的掩膜混合。

### 视频（`clean_clips.py`）

```
采样多帧取检测框并集 → 掩膜 dilate → 逐帧 cv2.inpaint(TELEA)
→ 落 PNG 序列 → ffmpeg -framerate <fps> -i f%04d.png -c:v libx264 -preset slow -crf 16
   -pix_fmt yuv420p -movflags +faststart out.mp4
```

两处水印都在暗部平坦区，修补后肉眼不可见；**保留原 fps 与帧数**，Remotion 侧配置不用改。

## 四、Remotion 代码组织（Constants-First）

```
src/index.ts                registerRoot
src/Root.tsx                <Composition> 注册
src/compositions/<name>/
  config.ts                 ← 唯一调参入口：VIDEO / PALETTE / TYPO / SHOTS / SUBTITLES / AUDIO / LOOK
  Shot.tsx                  单镜：缓入缓出运镜 + 交叉溶解 + 光晕
  Subtitles.tsx             字幕三种排布：lower / center / right
  Overlays.tsx              颗粒 / 暗角 / 浮尘 / 烛光闪烁 / 开场黑场
  VideoComposition.tsx      图层合成
```

### 必须踩对的几件事

**1. 交叉溶解不要"两边同时淡出"**（本项目实测缺陷）
```
旧镜保持 opacity = 1（不淡出），新镜叠上去淡入 12 帧，时间轴交叠即可
→ 结果才是真正的 (1-t)A + tB
反面做法（旧镜也淡出）：交叠点 = 0.5B + 0.25A，平均亮度比前后低约 11%，转场处"暗一下"
验证方法：抽交叠前后若干帧算 mean L，看曲线是否出现局部极小值
```

**2. 动态效果一律 `useCurrentFrame()` + `interpolate(clamp)` / 自写确定性伪随机**
```ts
// 用 sin 叠加而不是 Math.random：连续不爆闪，且渲染可复现
const flicker = (frame, seed = 0) =>
  0.5 + 0.5 * (Math.sin(frame*0.53+seed*1.7)*0.45
             + Math.sin(frame*0.19+seed*3.1+1.3)*0.35
             + Math.sin(frame*1.37+seed*0.7+2.2)*0.2);
```
颗粒用**预生成 PNG 平铺 + 每帧位移**（`backgroundPosition` 取模），比 SVG feTurbulence 每帧换 seed 快得多。

**3. 运镜要缓入缓出**：`easeInOut(t) = t*t*(3-2t)`。匀速推镜"很数码"。

**4. 字幕避让画面高亮主体**
- `letterSpacing` 会在末字后也留一份字距 → **居中时必须用等量 `textIndent` 补偿**，否则视觉偏左。
- **字号 × (1+字距) × 字数** 要算清楚，别撞边缘。
- **定格字别压在烛火/灯焰上**（本项目「致良知，事上练。」居中时被火苗烧穿 → 改排到右侧纯暗部）。
  出图后一定要回看这一帧。

**5. 转场用 `<Sequence from durationInFrames>` 交叠，不加淡出即可溶解**；
`<Video playbackRate>` 做慢镜，`objectFit: cover` + `scale ≥ 1` 保证运镜不露边。

## 五、环境音（纯代码合成，零版权风险）

`prep_assets.py` 用 numpy 生成 48kHz 立体声 WAV，Remotion 里 `<Audio src={staticFile(...)} />`：

- **风声**：棕噪（`cumsum` 白噪归一）→ FFT 带通 60–700Hz → 两层慢 LFO（0.06/0.14Hz）+ 阵风包络
- **烛火噼啪**：泊松脉冲 + 指数衰减 + 带通 900–6500Hz，约 7 次/秒，另加几声清脆爆裂
- 整体压轻（峰值约 −19 dBFS），首尾淡入淡出
- 立体声两声道用不同 seed，避免完全相干

## 六、成片质检清单（`qa_final.py`）

```
ffmpeg -i 看 Duration / Video: / Audio:   ← 确认时长、分辨率、fps、有音轨
交叠区 mean L 曲线                          ← 确认无亮度塌陷
关键帧回看（首帧 / 转场中 / 每镜 / 末帧）      ← 确认字幕、水印、构图
```

## 七、交付

- 成片 + 制作说明落桌面（本用户约定：`Desktop\视频交付\`）
- 说明里写清：规格、分镜时间轴、音频做法、素材来源、**怎么改（config.ts 常量）**、已知取舍
- 用 `present_files` 把 MP4 与说明一起呈上

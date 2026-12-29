# 产品设计流程专家团（Design OS）

一套引导式产品规划与 UI 设计流程，转化自 GitHub 开源项目 [buildermethods/design-os](https://github.com/buildermethods/design-os)。核心理念：**先把"做什么"想清楚并形成规格与共识，再交给编码 Agent 实现**——避免让编码 Agent 同时决定设计和实现。

## 类型

Team 型（多角色协作团队）· 行业分类 01-ProductDesign（产品设计）

## 功能

主理人「顾周全」（产品设计总监）按四阶段编排，把原仓库的 10 个流程命令映射到 6 位阶段成员；每位成员独立产出，主理人中转信息并汇总汇报：

| 阶段 | 成员 | 职业 | 覆盖的原命令 |
|------|------|------|------------|
| — | 顾周全 | 产品设计总监（主理人） | 编排调度 |
| 1 产品规划 | 蓝图远 product-planner | 产品愿景规划师 | product-vision / product-roadmap / data-shape |
| 2 设计系统 | 陶一格 design-system-designer | 设计系统设计师 | design-tokens |
| 2 应用外壳 | 梁立柱 shell-designer | 应用外壳设计师 | design-shell |
| 3 分区设计 | 段清析 section-shaper | 分区规格设计师 | shape-section / sample-data |
| 3 界面与截图 | 盛景明 screen-designer | 界面设计师 | design-screen / screenshot-design |
| 4 导出交付 | 齐备至 delivery-exporter | 交付导出师 | export-product |

### 完整流程（Workflow A）

1. **产品规划** — 对话式定义产品愿景，生成产品概述、路线图、数据形态
2. **设计系统** — 选择配色（Tailwind）与字体（Google Fonts），生成设计令牌
3. **应用外壳** — 确定导航与布局，生成外壳规格与组件
4. **分区设计**（对每个分区循环）— 规格与示例数据 → 屏幕设计组件（预加载 `frontend-design` 审美 Skill）→ 截图
5. **导出交付** — 生成 `product-plan/` 交付包（提示词、分里程碑实施说明、设计系统、数据契约、组件、测试规格）并打包 zip

也支持 Workflow B：单项直调（例如只做配色、只导出交付包）。

## 附带的 Skill

- `skills/frontend-design/SKILL.md`：来自原仓库的审美 Skill，由界面设计师自动预加载，用于生成有辨识度、避免"AI 味"的生产级前端界面。

## 使用示例

- 我有一个产品想法，帮我从产品愿景开始，一步步完成规划、设计和导出交付包。
- 帮我定义产品设计系统的配色和字体。
- 为这个分区生成规格、示例数据和 TypeScript 类型。
- 我已完成所有分区设计，请导出完整的交付包给编码 Agent。

## 重要说明

- 所有产出相对当前工作目录：`product/`（产品定义）、`src/sections/` 与 `src/shell/`（屏幕设计）、`product-plan/`（交付包）。
- 屏幕设计组件采用 props 驱动、可移植；预览包装是唯一引入示例数据的文件，不参与导出。
- 若当前工作目录未初始化 Design OS 的 React 应用骨架，组件类文件只能作为设计稿/规范产出，需集成到目标 React 项目后才能预览与截图。
- 截图功能依赖当前环境可用的浏览器自动化工具（如 Playwright MCP），不可用时会如实说明，不虚构截图。

## 头像

头像已自动生成于 `avatars/` 目录（8 张，512×512 PNG，单张 <500KB），统一漫画插画风格与暖橙珊瑚色调（对应产品设计分类）。可手动替换为自定义头像（PNG/JPG、512×512、≤500KB），文件名需与 plugin.json 声明一致。

## 安装与注册

专家包已放置在专家目录：

```
~\.workbuddy\plugins\marketplaces\my-experts\plugins\design-os/
```

重新注册命令（修改内容后需执行）：

```bash
python3 scripts/register_expert.py ~/.workbuddy/plugins/marketplaces/my-experts/plugins/design-os
```

## 打包分享

```bash
python3 scripts/package_expert.py ~/.workbuddy/plugins/marketplaces/my-experts/plugins/design-os
```

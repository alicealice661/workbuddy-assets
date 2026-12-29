---
version: 1.0.0
name: cc-switch-codex
display_name: "CC Switch × Codex 快速上手"
display_name_en: "CC Switch × Codex Quick Start"
description: "用 CC Switch 快速部署和切换 Codex CLI 供应商的实战流程。当用户要安装 Codex、配置 Codex 的中转/官方 API、切换 Codex 供应商、排查 codex 命令找不到或切换不生效时使用。触发词：装 Codex、Codex 配置、CC Switch 配 Codex、codex 供应商、codex 命令找不到、config.toml、auth.json、Codex 中转、Responses API 报错。"
description_zh: "用 CC Switch 快速部署和切换 Codex CLI 供应商的实战流程。当用户要安装 Codex、配置 Codex 的中转/官方 API、切换 Codex 供应商、排查 codex 命令找不到或切换不生效时使用。触发词：装 Codex、Codex 配置、CC Switch 配 Codex、codex 供应商、codex 命令找不到、config.toml、auth.json、Codex 中转、Responses API 报错。"
description_en: "Deploy Codex CLI and manage its providers via CC Switch: install, PATH fixes, provider switching, and common failure diagnosis."
---

# CC Switch × Codex 快速上手

目标：**从零到 Codex 能跑通，5 分钟内完成**。核心是三步——装 CLI、修 PATH、用 CC Switch 配供应商。

## 适用判断（先分流，别乱装）

| 用户情况 | 走哪条路 | 需要 CC Switch |
|---|---|---|
| 有 ChatGPT Plus/Pro 订阅 | `codex login` 浏览器 OAuth，官方额度 | ❌ 不需要 |
| 无订阅，能访问 OpenAI | 官方 API Key，按量付费 | 可选（只管 Key 管理） |
| 国内 / 用中转服务 / 要多供应商比价 | 中转 Base URL + Key | ✅ 强烈推荐 |

先问一句：「你有 ChatGPT 订阅吗？」——答案决定后面所有步骤。

## 第一步：环境检查

跑 `scripts/check_env.sh`，或手工确认：

```bash
node --version   # 必须 ≥ 22（npm 安装方式硬要求）
npm --version    # ≥ 10
git --version    # 建议 ≥ 2.23，Codex 会自主改代码，Git 是回滚保险
which codex      # 已装则跳过第二步
```

Node 缺失 → 装 LTS 版（nodejs.org 或 `brew install node@22`）。

## 第二步：安装 Codex CLI

```bash
npm install -g @openai/codex

# 国内下载慢
npm install -g @openai/codex --registry=https://registry.npmmirror.com

codex --version   # 输出版本号即成功
```

**包名必须带 `@openai/` 前缀**。npm 上那个裸 `codex` 是 2012 年的无关老包，装错会报莫名其妙的错。

## 第三步：修 PATH（最高频的坑）

npm 全局安装目录常常不在系统 PATH，表现为「装好了但 `codex: command not found`」。

```bash
# 1. 找到 bin 目录
npm prefix -g          # 输出路径 + /bin 就是 codex 所在目录

# 2. 验证是否已在 PATH
echo $PATH | tr ':' '\n' | grep -F "$(npm prefix -g)/bin"

# 3. 不在则写入 shell 配置
echo 'export PATH="'"$(npm prefix -g)"'/bin:$PATH"' >> ~/.zshrc
source ~/.zshrc

# 4. 严格验证：干净环境是否可用（关键，别用当前 shell 自测）
env -i HOME=$HOME SHELL=/bin/zsh /bin/zsh -ic 'which codex && codex --version'
```

`/usr/local/bin` 建软链需要 sudo，**优先改 PATH，不要加 sudo**。

坑中坑：`zsh -lc 'which codex'` 会继承父进程 PATH，看起来能用其实是假象。必须用 `env -i` 清环境再测。

## 第四步：CC Switch 配供应商

1. 打开 CC Switch → 左侧选 **Codex**
2. 点「**+ 添加供应商**」
   - **选预设**：内置 90+ 供应商（PackyCode、APINebula、AICodeMirror、OpenRouter 等），选中自动填名称和 URL
   - **手动**：任何 OpenAI 兼容中转，填三样 → 名称 / Base URL（形如 `https://xxx.com/v1`）/ API Key
3. 点「**启用**」。CC Switch 自动改写：
   - `~/.codex/config.toml` — 模型与接口地址
   - `~/.codex/auth.json` — Key（加密，权限 600）
4. 切换供应商 = 点另一家的「启用」，秒级生效，旧配置不丢

### 三种连接模式

| 模式 | 原理 | 何时用 |
|---|---|---|
| **直连** | Codex 直连供应商，CC Switch 只改配置文件 | 默认，先跑通这个 |
| **路由** | 请求经本机 `127.0.0.1` 转发，可格式转换/故障转移/熔断 | 主供应商不稳、要挂备用 |
| **聚合** | 多供应商模型同列在 Codex 的 `/model` 里 | 一个会话里随时换模型 |

顺序：**先直连跑通，再上路由**。一上来就开路由，出问题分不清是供应商还是路由。

## 第五步：验证

```bash
cd ~/某个项目
codex            # 进入 TUI
# 会话内输入
/status          # 确认当前供应商和模型
```

`/status` 显示的供应商/模型与 CC Switch 里启用的一致 = 成功。

## 常见故障速查

| 现象 | 原因 | 处置 |
|---|---|---|
| `codex: command not found` | npm bin 目录不在 PATH | 见第三步，用 `env -i` 验证 |
| 切换供应商后不生效 | 配置未写入 / 终端缓存 | 重开终端；检查 CC Switch 的「路由接管」设置 |
| 中转报错 / 400 / 模型不支持 | 中转只有 Chat Completions，新版 Codex 走 **Responses API** | 换支持 Responses 的中转；或开本地路由做格式转换 |
| `EACCES` 权限错误 | npm 全局目录不可写 | `npm config set prefix '~/.npm-global'`，其 bin 加进 PATH |
| 升级后版本号没变 | zsh 命令缓存 | `rehash` 或重开终端；`which -a codex` 查是否有多个副本 |
| 浏览器 OAuth 打不开 | 网络受限 | 改走中转 + API Key |
| 多个 codex 副本打架 | 混用 npm / brew / 二进制 | 一台机器只用一种安装方式 |

## 硬性纪律

1. **一台机器只用一种安装方式**（npm 或 brew 或二进制），混装必出玄学问题
2. **项目先 `git init` 再让 Codex 动手**，它是会真改文件的
3. **不要 sudo 装 npm 全局包**，改 PATH 而不是提权
4. 交付前必须验证两件事：`codex --version` 有输出、`/status` 供应商正确
5. 中转 Key 只写进 CC Switch 或 `auth.json`，不要贴进聊天记录、不要提交到 Git

## 交付话术模板

> 已装 Codex CLI {版本}，位置 {路径}。PATH 已写入 ~/.zshrc 并用干净环境验证通过。
> 下一步只需在 CC Switch 选 Codex → 添加供应商 → 启用，然后 `cd 项目 && codex`，输入 `/status` 确认。

#!/usr/bin/env bash
# Codex CLI 环境自检：node/npm/git/codex/PATH/配置文件
set -u

ok()   { printf '  [OK]   %s\n' "$1"; }
warn() { printf '  [WARN] %s\n' "$1"; }
bad()  { printf '  [FAIL] %s\n' "$1"; }

echo "== Codex 环境自检 =="

need_node=22

if command -v node >/dev/null 2>&1; then
  v=$(node -v | sed 's/^v//')
  major=${v%%.*}
  if [ "$major" -ge "$need_node" ]; then ok "node v$v"; else bad "node v$v (<22，npm 安装会失败)"; fi
else
  bad "未安装 node（需 >=22）"
fi

if command -v npm >/dev/null 2>&1; then
  nv=$(npm -v)
  nmajor=${nv%%.*}
  if [ "$nmajor" -ge 10 ]; then ok "npm $nv"; else warn "npm $nv（建议 >=10）"; fi
else
  bad "未安装 npm"
fi

if command -v git >/dev/null 2>&1; then ok "git $(git --version | awk '{print $3}')"; else warn "未安装 git（Codex 改代码后无法回滚）"; fi

if command -v codex >/dev/null 2>&1; then
  ok "codex $(codex --version 2>/dev/null | head -1)  @ $(command -v codex)"
else
  bad "codex 未安装或不在 PATH：npm install -g @openai/codex"
fi

if command -v npm >/dev/null 2>&1; then
  bindir="$(npm prefix -g 2>/dev/null)/bin"
  case ":$PATH:" in
    *":$bindir:"*) ok "npm global bin 已在 PATH: $bindir" ;;
    *) bad "npm global bin 不在 PATH: $bindir  （echo 'export PATH=\"$bindir:\$PATH\"' >> ~/.zshrc）" ;;
  esac
fi

[ -f "$HOME/.codex/config.toml" ] && ok "~/.codex/config.toml 存在" || warn "~/.codex/config.toml 不存在（尚未通过 CC Switch 配置供应商）"
[ -f "$HOME/.codex/auth.json" ]   && ok "~/.codex/auth.json 存在"   || warn "~/.codex/auth.json 不存在（尚无 API Key / 登录态）"

echo "== 自检结束 =="

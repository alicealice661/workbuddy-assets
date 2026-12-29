#!/bin/bash
# 环境自检脚本（沙箱友好，即使无 browser-act 也能正常退出 0）
echo "=== BrowserAct Local Skill 环境检查 ==="
if command -v browser-act >/dev/null 2>&1; then
  echo "[OK] browser-act CLI 已安装"
  browser-act --version 2>/dev/null || echo "版本信息获取失败，但命令存在"
  exit 0
else
  echo "[INFO] 未检测到 browser-act CLI"
  echo "建议安装：uv tool install browser-act-cli --python 3.12"
  echo "当前将使用纯指令降级模式（模式 B）"
  exit 0
fi

#!/bin/bash
# e2e-tester 环境自检：node / @playwright/test / chromium
set -u
FAIL=0
NODE_BIN="/Users/neo/.workbuddy/binaries/node/versions/22.22.2-3/bin/node"
NODE_MODULES="/Users/neo/.workbuddy/binaries/node/workspace/node_modules"
PW_CACHE="$HOME/Library/Caches/ms-playwright"

echo "== e2e-tester 环境自检 =="

# 1. Node
if [ -x "$NODE_BIN" ]; then
  echo "[OK] Node: $("$NODE_BIN" --version)"
else
  echo "[FAIL] 托管 Node 不存在: $NODE_BIN"
  FAIL=1
fi

# 2. @playwright/test
PW_VERSION="$("$NODE_BIN" "$NODE_MODULES/@playwright/test/cli.js" --version 2>/dev/null)"
if [ -n "$PW_VERSION" ]; then
  echo "[OK] @playwright/test: $PW_VERSION"
else
  echo "[FAIL] @playwright/test 未安装，执行:"
  echo "  cd /Users/neo/.workbuddy/binaries/node/workspace && $NODE_BIN/../npm install -D @playwright/test"
  FAIL=1
fi

# 3. Chromium 二进制
CHROMIUM_DIR=$(ls -d "$PW_CACHE"/chromium-* 2>/dev/null | head -1)
HEADLESS_DIR=$(ls -d "$PW_CACHE"/chromium_headless_shell-* 2>/dev/null | head -1)
if [ -n "$CHROMIUM_DIR" ] || [ -n "$HEADLESS_DIR" ]; then
  echo "[OK] Chromium: ${CHROMIUM_DIR:-$HEADLESS_DIR}"
else
  echo "[FAIL] Chromium 未下载，执行（走国内镜像，约 100MB）:"
  echo "  cd /Users/neo/.workbuddy/binaries/node/workspace && \\"
  echo "  PLAYWRIGHT_DOWNLOAD_HOST=https://cdn.npmmirror.com/binaries/playwright \\"
  echo "  $NODE_BIN node_modules/@playwright/test/cli.js install chromium"
  FAIL=1
fi

if [ "$FAIL" -eq 0 ]; then
  echo "== 环境就绪 =="
  exit 0
else
  echo "== 环境未就绪，按上述提示修复后重试 =="
  exit 1
fi

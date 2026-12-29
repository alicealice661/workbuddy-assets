#!/bin/bash
# e2e-tester 项目初始化：向目标项目注入 playwright.config.ts 与 tests/e2e 目录
# 用法: init_project.sh /path/to/target-project
set -eu
SKILL_DIR="$(cd "$(dirname "$0")/.." && pwd)"
TARGET="${1:-}"
if [ -z "$TARGET" ]; then
  echo "用法: $0 /path/to/target-project" >&2
  exit 1
fi
if [ ! -d "$TARGET" ]; then
  echo "目标目录不存在: $TARGET" >&2
  exit 1
fi
cd "$TARGET"

# 1. 写入 playwright.config.ts（不覆盖已有配置）
if [ -f "playwright.config.ts" ]; then
  echo "[SKIP] playwright.config.ts 已存在，不覆盖"
else
  cp "$SKILL_DIR/assets/playwright.config.template.ts" playwright.config.ts
  echo "[OK] 已生成 playwright.config.ts"
fi

# 2. 创建测试目录结构
mkdir -p tests/e2e/pages test-results
touch tests/e2e/.gitkeep tests/e2e/pages/.gitkeep
echo "[OK] 已创建 tests/e2e/{pages}/ 与 test-results/"

# 3. .gitignore 追加
GITIGNORE_ENTRIES="
# playwright
test-results/
playwright-report/
.env
"
if [ -f ".gitignore" ]; then
  if ! grep -q "test-results/" .gitignore 2>/dev/null; then
    printf "%s\n" "$GITIGNORE_ENTRIES" >> .gitignore
    echo "[OK] 已向 .gitignore 追加 test-results/ playwright-report/ .env"
  else
    echo "[SKIP] .gitignore 已包含相关条目"
  fi
else
  printf "%s\n" "$GITIGNORE_ENTRIES" > .gitignore
  echo "[OK] 已创建 .gitignore"
fi

# 4. 依赖说明（@playwright/test 由全局托管 node_modules 提供，通过 NODE_PATH 解析）
cat <<'EOF'

初始化完成。运行测试：
  NODE_PATH=/Users/neo/.workbuddy/binaries/node/workspace/node_modules npx playwright test

如项目需要本地安装依赖（CI 场景）：
  npm install -D @playwright/test
EOF

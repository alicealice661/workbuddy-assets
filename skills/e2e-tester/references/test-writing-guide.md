# e2e 测试用例编写规范

## 目录结构

```
tests/e2e/
├── pages/            # Page Object Model（页面对象）
│   ├── base.page.ts
│   └── login.page.ts
├── fixtures/         # 共享 fixture（登录态、测试数据）
│   └── auth.ts
├── login.spec.ts     # 按页面/功能模块拆分 spec
└── checkout.spec.ts
```

## Page Object 规范

- 每个页面一个类，只暴露**行为方法**（`login(user, pwd)`）和**定位器**，不暴露原始选择器给用例
- BasePage 封装公共操作：`goto`、等待网络空闲、公共等待
- 断言写在 spec 里，不写在 POM 里

```ts
// pages/login.page.ts
import { Page, Locator } from '@playwright/test';

export class LoginPage {
  readonly page: Page;
  readonly usernameInput: Locator;
  readonly passwordInput: Locator;
  readonly submitBtn: Locator;

  constructor(page: Page) {
    this.page = page;
    this.usernameInput = page.getByTestId('login-username');
    this.passwordInput = page.getByTestId('login-password');
    this.submitBtn = page.getByRole('button', { name: '登录' });
  }

  async login(username: string, password: string) {
    await this.usernameInput.fill(username);
    await this.passwordInput.fill(password);
    await this.submitBtn.click();
  }
}
```

## 选择器优先级

1. `page.getByTestId('xxx')` — 优先；若项目没有 data-testid，建议在开发配合时补上
2. `page.getByRole('button', { name: '提交' })` — 次选，符合可访问性语义，较稳定
3. `page.getByText('订单详情')` / `getByLabel` / `getByPlaceholder` — 文本可见且稳定时可用
4. **禁止**：CSS 类名（如 `.btn-primary`）、绝对 XPath（`/html/body/div[2]/...`）、`:nth-child` 链

## 断言规范

- 一律用 `expect(locator).toHaveXxx()` 系列（自带自动重试等待），不要用 `await locator.textContent()` 后做同步比较
- 常用：`toHaveURL` / `toHaveTitle` / `toBeVisible` / `toHaveText` / `toContainText` / `toHaveCount`
- 页面跳转后先 `await expect(page).toHaveURL(/expected/)` 再做后续断言

```ts
test('提交订单后跳转详情页', async ({ page }) => {
  await checkoutPage.submit();
  await expect(page).toHaveURL(/\/order\/detail/);
  await expect(page.getByTestId('order-status')).toHaveText('待支付');
});
```

## 用例设计原则

- **独立性**：每个 test 可单独跑（`--grep`），不依赖其他用例的执行顺序和数据残留
- **自准备数据**：需要的数据在 test/`beforeEach` 内自行创建（API 或 UI 操作），不依赖上次运行
- **AAA 结构**：Arrange（准备）→ Act（操作）→ Assert（断言），用注释分隔
- **命名**：中文描述用户行为，如 `'已登录用户可以添加商品到购物车'`
- **核心路径优先**：登录 → 主流程 → 支付/提交 → 异常分支（空态、错误提示），再考虑边缘情况

## 登录态处理（storageState 方案）

```ts
// tests/e2e/auth.setup.ts — 全局 setup，登录一次并缓存会话
import { test as setup, expect } from '@playwright/test';

const authFile = 'test-results/.auth/user.json';

setup('登录并缓存会话', async ({ page }) => {
  const username = process.env.E2E_USERNAME!;
  const password = process.env.E2E_PASSWORD!;
  await page.goto('/login');
  await page.getByTestId('login-username').fill(username);
  await page.getByTestId('login-password').fill(password);
  await page.getByRole('button', { name: '登录' }).click();
  await expect(page).not.toHaveURL(/login/);
  await page.context().storageState({ path: authFile });
});
```

config 中注册：

```ts
{
  name: 'setup',
  testMatch: /auth\.setup\.ts/,
},
{
  name: 'authenticated',
  dependencies: ['setup'],
  use: { storageState: 'test-results/.auth/user.json' },
  testMatch: /.*\.spec\.ts/,
}
```

- 凭据从 `.env` 读取（`E2E_USERNAME` / `E2E_PASSWORD`），`.env` 必须在 .gitignore 中
- 登录接口可直接调用时（`page.request.post`），用 API 登录代替 UI 登录，速度更快更稳定

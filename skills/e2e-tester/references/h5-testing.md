# H5 移动端测试专项

## 视口与设备模拟

模板 config 已内置 `mobile` project（`devices['iPhone 13']`：390x844 视口、UA、touch 支持、DPR=3）。要点：

- **必须显式指定 `browserName: 'chromium'`**：iPhone/Pixel 设备预设默认使用 WebKit/Firefox，本机仅装 Chromium，不指定会报"Executable doesn't exist"环境错误（模板已处理，勿删该行）

- **只跑 H5**：`npx playwright test --project=mobile`
- **双端对照**：desktop + mobile 同时跑，同一用例在两个 project 下执行
- 自定义设备：`devices` 里可换 `iPhone 15 Pro Max`、`Pixel 7` 等，覆盖小屏与安卓
- 需要横屏时：`use: { ...devices['iPhone 13'], viewport: { width: 844, height: 390 } }`

## Touch 交互

- `tap()` 代替 `click()`（touch 设备下 Playwright 自动分发 touch 事件）
- 滑动：`page.touchscreen.tap` + 手势库，或直接 `locator.dispatchEvent` / `mouse.wheel` 触发滚动；对 swiper/carousel 组件优先调用其 API 而非模拟手势
- 长按：`locator.tap({ delay: 800 })`
- 下拉刷新/上拉加载等自定义手势组件，若手势模拟不稳定，改用组件暴露的内部方法或直接断言数据态

## 与微信内置浏览器（WeChat WebView）的差异

真实微信 H5 与模拟器存在差异，测试时注意：

1. **UA 检测**：部分页面按 UA 返回不同内容。可在 config 中覆盖 UA：
   ```ts
   use: {
     userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) ... MicroMessenger/8.0.47',
   }
   ```
2. **JS-SDK 权限**（wx.config 签名、支付、分享）：模拟器**无法**覆盖，用例中只断言"调起了 JS-SDK 前的页面状态"，支付流程需真机人工验证
3. **登录授权**：微信 OAuth 静默登录在模拟器走不通，用 storageState 注入 mock 会话，或后端提供测试登录接口
4. 字体缩放、深色模式：`use: { colorScheme: 'dark' }` 可测深色模式

## 移动端特有断言

- **布局溢出**：检查横向滚动条
  ```ts
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth > document.documentElement.clientWidth
  );
  expect(overflow).toBeFalsy();
  ```
- **viewport meta**：`expect(page).toHaveTitle` 之外，可断言 `<meta name="viewport">` 存在
- **rem/vw 适配**：关键元素断言尺寸比例而非绝对像素
- **固定底栏遮挡**：底部按钮 `toBeVisible()` 且在视口内（`boundingBox()` 与 viewport 高度比较）

## 性能与稳定性

- H5 页面首屏常依赖图片懒加载，断言前用 `expect(locator).toBeVisible()` 自动等待即可，勿加固定 `waitForTimeout`
- 弱网模拟：`page.route` 拦截接口加 `delay`，测试 loading 态与超时兜底

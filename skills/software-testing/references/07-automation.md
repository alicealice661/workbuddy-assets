# 测试自动化：单元、接口、UI 与覆盖率

对应知识库资产：《单元测试编写规范》《UI元素最佳定位实践》《Cantata代码覆盖率工具配置指引》

## 一、自动化分层策略

| 层级 | 占比 | 谁写 | 工具示例 | 特点 |
|---|---|---|---|---|
| 单元测试 | ~70% | 开发 | JUnit、pytest、Jest、GoTest | 快、稳、定位准 |
| 接口/集成 | ~20% | 开发 + 测试开发 | Postman/Newman、RestAssured、HttpRunner、pytest+requests | 性价比最高 |
| UI / E2E | ~10% | 测试开发 | Selenium、Playwright、Cypress、Appium | 慢、脆、维护贵 |

**选型原则**：越靠近底层，自动化收益越高、成本越低。不要把自动化做成"把手工用例照抄成脚本"。

---

## 二、单元测试编写规范

### 测试覆盖范围
1. 覆盖**核心业务逻辑、公共工具类、核心接口、复杂计算模块**
2. **必测场景**：
   - 正常流程
   - 边界值
   - 异常参数
   - 空值输入（null / 空串 / 空集合）
   - 错误参数
   - 权限校验
3. 优先覆盖核心代码与高风险模块，非核心冗余代码可酌情简化

### 测试设计原则

| 原则 | 说明 |
|---|---|
| **独立性** | 单个测试用例相互独立，不依赖外部数据与其他用例执行顺序 |
| **可重复性** | 任何环境、任何次数执行结果一致（无时间依赖、无随机、无环境依赖） |
| **单一职责** | 一个用例只验证一个行为点 |
| **快速** | 单测应秒级完成，慢测试会拖垮 CI |
| **自描述** | 测试名即文档，如 `shouldThrowException_whenAmountIsNegative` |
| **不测实现** | 测行为而非内部实现细节，否则重构即崩 |
| **外部依赖隔离** | 用 Mock / Stub 隔离数据库、网络、文件系统 |

### 命名规范

| 语言 | 推荐命名 |
|---|---|
| Java | `methodName_shouldExpectedBehavior_whenStateUnderTest` |
| Python | `test_<被测方法>_<场景>_<预期>` |
| JavaScript | `describe('模块')` + `it('should ... when ...')` |

### 经典结构：AAA / Given-When-Then

```java
@Test
void withdraw_shouldThrowException_whenBalanceIsInsufficient() {
    // Arrange（Given）：准备数据与依赖
    Account account = new Account(BigDecimal.valueOf(100));

    // Act（When）：执行被测行为
    Executable action = () -> account.withdraw(BigDecimal.valueOf(200));

    // Assert（Then）：验证结果
    assertThrows(InsufficientBalanceException.class, action);
    assertEquals(BigDecimal.valueOf(100), account.getBalance());
}
```

### 单元测试验收标准
- [ ] 核心模块行覆盖率 ≥ 70%（金融/嵌入式要求更高）
- [ ] 全量单测执行时间 < 5 分钟
- [ ] CI 中每次提交自动触发，失败阻断合并
- [ ] 无被 `@Ignore` 长期跳过的测试
- [ ] 每个测试都有断言（禁止空测试）
- [ ] 无 `Thread.sleep` 等不稳定等待

---

## 三、UI 元素定位最佳实践

UI 元素定位是 UI 自动化（Selenium、Appium）中**最关键的一环**。定位器质量直接影响脚本的**稳定性、可维护性和执行效率**。

### 定位器优先级（从高到低）

| 优先级 | 定位策略 | 示例 | 适用场景 |
|---|---|---|---|
| **1** | `id` | `driver.findElement(By.id("username"))` | 元素有唯一且稳定的 id 属性，且开发不会轻易修改 |
| **2** | `name` | `driver.findElement(By.name("username"))` | 元素有唯一 name 属性 |
| **3** | `data-*` 自定义属性 | `By.cssSelector("[data-testid='submit-btn']")` | **强烈推荐**：专门为测试埋点，与样式解耦 |
| **4** | `cssSelector` | `By.cssSelector(".login-form > input.btn")` | 结构稳定的场景，性能好 |
| **5** | `linkText` / `partialLinkText` | `By.linkText("忘记密码")` | 链接元素，文案稳定 |
| **6** | `xpath`（相对路径） | `By.xpath("//button[text()='提交']")` | 无其他可选时；**必须用相对路径** |
| **❌ 避免** | 绝对 XPath | `/html/body/div[3]/div[2]/button` | 结构一变就崩，绝不用于生产脚本 |
| **❌ 避免** | 纯 Class 名 | `By.className("btn-primary")` | 样式重构即失效 |

### 稳定性实践

1. **推动开发添加测试专用属性**
   ```html
   <button data-testid="login-submit">登录</button>
   ```
   这是最有效的一招——把定位从"碰运气"变成"契约"。

2. **优先显式等待，禁止 Thread.sleep**
   ```java
   new WebDriverWait(driver, Duration.ofSeconds(10))
       .until(ExpectedConditions.elementToBeClickable(By.id("submit")));
   ```

3. **使用 Page Object 模式**
   - 页面元素与操作封装为页面类，业务脚本只调用页面方法
   - 元素变更只需改一处（页面类），不影响用例

4. **定位器集中管理**：所有 locator 统一放在页面类或独立常量文件，不散落在用例中

5. **避免依赖索引**：`//div[3]`、`nth-child(2)` 极不稳定

6. **iframe / 新窗口**：必须先 `switchTo()`，否则报 `NoSuchElementException`

7. **失败自动截图 + 页面源码留存**，便于定位

### 常见元素处理

| 场景 | 处理方式 |
|---|---|
| 下拉框 | 用 `Select` 类而非模拟点击 |
| 隐藏元素 | 先滚动到可视区，或用 JS 执行器 |
| 动态 loading | 等待 loading 遮罩消失再操作 |
| 弹窗 alert | `driver.switchTo().alert()` |
| 文件上传 | `sendKeys(文件路径)`，不用系统文件框 |
| 富文本 | `executeScript` 注入内容 |

---

## 四、接口自动化

### 框架选型
| 工具 | 语言 | 特点 |
|---|---|---|
| Postman + Newman | - | 上手快，适合小团队与教学 |
| HttpRunner | Python | YAML 驱动，国人开发，中文文档友好 |
| pytest + requests | Python | 灵活，适合复杂断言与数据驱动 |
| RestAssured | Java | Java 技术栈主流，BDD 风格 |
| JMeter | - | 兼顾性能，适合接口+性能一体 |

### 关键实践
1. **数据驱动**：用例与数据分离（CSV / YAML / Excel）
2. **断言要全**：状态码 + 业务码 + 关键字段 + **数据库校验**
3. **接口关联**：提取上游响应（Token、订单号）注入下游请求
4. **环境隔离**：配置化环境地址，一套脚本跑多环境
5. **用例独立性**：每条用例自带数据准备与清理（setup/teardown）
6. **失败重试不滥用**：仅对网络抖动重试，业务逻辑失败必须失败
7. **接入 CI**：提交即触发，结果推送群/邮件

---

## 五、代码覆盖率

### 覆盖率指标（由弱到强）

| 指标 | 说明 | 强度 |
|---|---|---|
| 语句覆盖 | 每行代码是否执行 | 最弱 |
| 判定/分支覆盖 | 每个判断的真假分支是否都执行 | 中 |
| 条件覆盖 | 每个子条件的真假是否都取到 | 中强 |
| **MC/DC 覆盖** | 修正条件判定覆盖，每个条件能独立影响判定结果 | **最强**，功能安全标准强制要求 |
| 路径覆盖 | 所有执行路径 | 理论最强，实践常不可行 |

### Cantata（C/C++ 白盒测试与覆盖率工具）

Cantata 是 QA Systems 推出的专业 C/C++ 白盒测试工具：
- 支持**语句覆盖、判定覆盖、条件覆盖、MC/DC 覆盖**等多种覆盖率指标
- 广泛适配 **DO-178C（航空）、ISO 26262（车载）、IEC 61508（工业）** 等功能安全标准
- 可实现**代码插桩、覆盖率数据采集、结果分析与合规报告一键生成**
- 支持 Eclipse 集成与命令行两种配置方式

**适用**：嵌入式、车载、工业控制等**合规性测试场景**。普通软件测试可用 JaCoCo（Java）、Coverage.py（Python）、gcov（C/C++）等轻量工具。

### 覆盖率实践要点
- 覆盖率是**手段不是目的**，100% 覆盖不等于无缺陷
- 关注**未覆盖的分支**而非百分比数字
- 核心业务模块要求高，工具类/配置类可放宽
- 增量覆盖率比全量覆盖率更有意义（新代码必须覆盖）
- 禁止为刷覆盖率写无断言的测试

---

## 六、自动化落地路线

| 阶段 | 目标 | 动作 |
|---|---|---|
| **0. 评估** | 判断值不值得做 | 被测系统是否稳定？回归频率高吗？用例可复用吗？<br>**需求天天变的功能不做自动化** |
| **1. 试点** | 验证价值 | 选 1 个稳定核心流程，做 20~30 条用例，跑通 CI |
| **2. 框架化** | 降低编写成本 | 封装基础层、数据驱动、报告、失败截图 |
| **3. 规模化** | 覆盖核心回归 | 接口自动化优先，UI 只补核心流 |
| **4. 运营** | 保持活性 | 每日定时执行 + 结果分析 + 失败用例 24h 内修复（**flakey 测试是自动化最大的杀手**） |

**失败预警信号**：
- 自动化用例失败率长期 > 20% → 环境问题或脚本脆弱，先修稳定性
- 无人维护失败用例 → 自动化已死，只是还在跑
- 维护耗时 > 手工执行耗时 → 选型或设计有问题

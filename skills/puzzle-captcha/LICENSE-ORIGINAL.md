# 原始作品来源与许可证

## 署名

- **项目**：FuckCaptcha
- **作者**：GitHub @yixinNB
- **版本**：V1.0（代码文件日期 2022-12-05；exe 构建 2020-01-29）
- **来源**：https://github.com/yixinNB/FuckCaptcha
- **本地原始路径**：`~\Desktop\FuckCaptcha-master\FuckCaptcha-master\`

## 许可证

原作品采用 **Creative Commons Attribution-NonCommercial-NoDerivatives 4.0 International**
（知识共享 署名—非商业性使用—禁止演绎 4.0 国际）
https://creativecommons.org/licenses/by-nc-nd/4.0/deed.zh

原作者在 README 中的原文声明：

> ## 声明
> 本项目仅供学习交流使用，禁止用于其他任何用途，否则自行承担法律责任
>
> 本项目仅用于学习使用，严禁一切非法用途。
> 由于传播、使用此工具所提供的信息而造成的任何直接或者间接的后果及损失，均由使用者本人负责，作者不为此承担任何责任。
> 未经网络安全部门及相关部门允许，不得善自使用本工具进行任何攻击活动，不得以任何方式将其用于商业目的。
> 本工具严禁用于非法用途，请遵守网络安全法，否则后果作者概不负责。

## 本 skill 与原作品的关系

| 事项 | 说明 |
|---|---|
| 是否包含原程序 | **否**。未收录 `FuckCaptcha.exe`、`NPOI*.dll`、轨迹 `*.xls`、`target.png` |
| 源码副本 | `reference/Form1.cs.original.txt` 为**逐字复制**，未作任何修改（符合 CC BY-NC-ND「允许复制与再分发」） |
| 文档副本 | `reference/README.original.md` 为**逐字复制** |
| 算法拆解 | `SKILL.md` 第 2 节为独立技术评述与参数说明，非对原作品的改编 |
| 商业使用 | **禁止**。本 skill 同样不得用于商业目的 |

## 使用边界

本 skill 仅用于**获得授权的测试环境**（自建系统 / 内部测试 / 书面授权项目）中的自动化测试。

禁止用于：第三方生产环境的验证码绕过、批量注册或登录、刷量、反爬对抗、绕过他人风控、任何商业用途。

## 安全提示

原始 `FuckCaptcha.exe` 为**未签名**的 .NET WinExe，且启动时会向第三方地址（`nc.cli.im`）发起请求并解析远端返回内容作为功能开关。**请勿运行该程序**，也不要将其放入开机启动项或任何自动执行目录。本 skill 不依赖该程序运行。

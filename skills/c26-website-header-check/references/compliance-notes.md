# 数据来源、观察边界与参考规范

本技能检查用户指定且自有或已授权的HTTP/HTTPS资源。请求使用SJAI-WebsiteHeaderCheck/1.1.1和公开联系邮箱标识，没有身份伪装、认证Cookie、代理轮换或IP轮换。无法访问时不以其它站点或旧数据充当同一结果。

--system-proxy为用户明确选用的已有固定系统代理，未改变设备配置；这条路径委托代理解析上游地址，不能说独立证明公网DNS。目标证书继续校验，代理拒绝或证书错误不绕过。CONNECT是额外代理连接过程，其次数与目标请求数分开保留。默认直连遇198.18等非公网解析仍拒绝，不能静默放宽全部地址检查。只将两种模式的实际证据分别登记。

HEAD和GET响应未必一致，每次记录方法、状态、实际URL、取得时间与字段。400/403可能为请求或访问拒绝，不能简单称HEAD不支持；只保留一次原兼容GET尝试并同时展示首个错误记录。重定向增加请求数量，循环、非法目标、超过5跳都终止，不猜最终地址。HTTPS证书失败不跳过验证。

九项计数只是非空字段数；空值、错误策略、已废弃字段均需单独解释。HSTS观察不能替代HTTPS部署检查，CSP须结合实际业务资源与多策略效果。未配置X-Frame-Options也可能另有CSP frame-ancestors防护；缺项不是漏洞证明。Cookie标志需从每个头的属性中解析，Cookie值中的secure字样不是Secure属性；属性缺失不直接断言所有浏览器行为一致。

报告保留重复头顺序和大小写，Cookie值及潜在凭据值隐藏。头对SHA是解析后的完整头对UTF8 JSON表示计算结果，不等于线上HTTP原字节哈希；经过脱敏的报告与该SHA不是同一字节序列。SHA只能辅助追溯，不能证明服务器真实性或字段语义有效。

自有内网须显式allow-private，无此参数不连接非公网解析地址。无论是否允许内网都拒绝未指定/组播地址，验证全部解析结果后固定连接地址；不宣称该地址检查本身就是网站授权或TLS验证。脚本不会修改服务器配置。

程序代码MIT与目标网站响应/参考文档使用权分开。用户应核具体网站条款，不能从“公开响应头”推导出任意数据集打包和传播权利。发布包只含原创代码、原创图标、使用说明、合成示例及必要来源链接，不含第三方Cookie、页面、批量头数据库或规范全文。

以下为技术解释的原始参考，说明为自行表述：

- HTTP方法、响应字段、重复字段与重定向：https://www.rfc-editor.org/rfc/rfc9110.html
- Cookie每条独立处理：https://www.rfc-editor.org/rfc/rfc6265.html
- HSTS策略：https://www.rfc-editor.org/rfc/rfc6797.html
- CSP多个策略：https://www.w3.org/TR/CSP3/
- 当前Cookie属性：https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Set-Cookie
- HSTS的HTTP边界：https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Strict-Transport-Security
- X-XSS-Protection废弃状态：https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/X-XSS-Protection
- 标准库HTTP客户端：https://docs.python.org/3.12/library/http.client.html

检查时点快照可能因CDN、地区、方法和路径不同而变化，不将一次响应概括成全站安全状态。AI生成的解释与建议须明确标记，事实字段来源为对应站点实际响应。

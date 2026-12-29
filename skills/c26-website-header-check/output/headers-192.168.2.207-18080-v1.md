# 网站响应头与安全配置检查

- 目标：http://192\.168\.2\.207:18080/
- 最终地址：http://192\.168\.2\.207:18080/
- 实际方法：GET；共1次请求，读取正文0字节
- 状态：200 OK
- 查询时间：2026\-11\-30T10:08:04\.787912\+00:00

## 基本信息

- Server：nginx/1\.31\.10
- Content\-Type：text/html
- Content\-Length：10881
- Date：Mon, 30 Nov 2026 10:07:35 GMT
- Connection：close

## 缓存相关头

- ETag："6b0d328f\-2a81"
- Last\-Modified：Mon, 30 Nov 2026 08:23:43 GMT

## 九项安全响应头

非空字段：0/9。此数字不是安全分数。

| 响应头 | 状态及全部值 | 作用与需核对项 |
| --- | --- | --- |
| Strict\-Transport\-Security | 无 | 浏览器收到合适的HTTPS策略后记住HTTPS要求；HTTP响应中的策略无效。 |
| Content\-Security\-Policy | 无 | 浏览器按策略限制资源等行为；具体效果须结合完整策略和业务。 |
| X\-Frame\-Options | 无 | 限制页面被框架嵌入；也须考虑CSP frame\-ancestors。 |
| X\-Content\-Type\-Options | 无 | nosniff控制浏览器对响应类型的嗅探。 |
| Referrer\-Policy | 无 | 规定浏览器发送来源信息的范围。 |
| Permissions\-Policy | 无 | 对支持的浏览器功能设置来源权限。 |
| Cross\-Origin\-Opener\-Policy | 无 | 控制跨源窗口关系；单独存在不证明完整跨源隔离。 |
| Cross\-Origin\-Resource\-Policy | 无 | 限制其它来源读取部分资源。 |
| X\-XSS\-Protection | 无 | 历史浏览器字段，现代浏览器已废弃；保留观察不作为安全保证。 |

## Cookie安全属性

响应未返回Set-Cookie。

## 完整请求记录与响应头

### 请求1
- GET http://192\.168\.2\.207:18080/；HTTP 200
- 取得时间：2026\-11\-30T10:08:04\.787912\+00:00
- 网络方式：direct；全部本机DNS地址已核且固定连接地址
- 代理CONNECT次数：0
- 完整头对序列SHA256：4795b0639ef0d83e784fd5c138f6f6f396d52d363c94fdc8368ad7948c2265e1

- Server：nginx/1\.31\.10
- Date：Mon, 30 Nov 2026 10:07:35 GMT
- Content\-Type：text/html
- Content\-Length：10881
- Last\-Modified：Mon, 30 Nov 2026 08:23:43 GMT
- Connection：close
- ETag："6b0d328f\-2a81"
- Accept\-Ranges：bytes

## 说明

- 9项数字为非空安全字段数量，不是安全分数。缺项不等于可利用漏洞，有项不等于有效保护。Cookie值已隐藏，策略需结合业务人工核对。
- 实际目标站点逐次HTTP响应头；无页面正文读取

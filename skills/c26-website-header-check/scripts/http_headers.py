"""Original standard-library header checker. No response body, cookie jar, or login."""
from __future__ import annotations
import argparse,datetime,hashlib,http.client,ipaddress,json,os,queue,re,socket,ssl,sys,threading,time,urllib.parse,urllib.request
from http.cookies import SimpleCookie,CookieError
from pathlib import Path
from client_io import DigestError,atomic_replace,bounded_read,exclusive_lock,markdown_text,write_new_output

VERSION='1.1.1'
UA='SJAI-WebsiteHeaderCheck/1.1.1 (mailto:865855743@qq.com)'
SECURITY=[
 ('Strict-Transport-Security','浏览器收到合适的HTTPS策略后记住HTTPS要求；HTTP响应中的策略无效。'),
 ('Content-Security-Policy','浏览器按策略限制资源等行为；具体效果须结合完整策略和业务。'),
 ('X-Frame-Options','限制页面被框架嵌入；也须考虑CSP frame-ancestors。'),
 ('X-Content-Type-Options','nosniff控制浏览器对响应类型的嗅探。'),
 ('Referrer-Policy','规定浏览器发送来源信息的范围。'),
 ('Permissions-Policy','对支持的浏览器功能设置来源权限。'),
 ('Cross-Origin-Opener-Policy','控制跨源窗口关系；单独存在不证明完整跨源隔离。'),
 ('Cross-Origin-Resource-Policy','限制其它来源读取部分资源。'),
 ('X-XSS-Protection','历史浏览器字段，现代浏览器已废弃；保留观察不作为安全保证。'),
]
INFO=['Server','Content-Type','Content-Length','Date','Connection','Location','Via','Powered-By','X-Powered-By']
CACHE=['Cache-Control','Expires','ETag','Last-Modified','Age','Vary','Pragma']
TOKEN=re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]+$")
LIMIT=128*1024
SYSTEM_PROXY=False

class HeaderReadBudget:
 def __init__(self,handle,sock,deadline):self.handle=handle;self.sock=sock;self.deadline=deadline;self.total=0
 def readline(self,size=-1):
  left=self.deadline-time.monotonic()
  if left<=0:fail('header_deadline','响应头读取总时间超过上限。')
  self.sock.settimeout(left)
  value=self.handle.readline(min(size if size>=0 else 65537,LIMIT-self.total+1));self.total+=len(value)
  if self.total>LIMIT:fail('header_limit','状态行与响应头总长度超过128KB。')
  return value
 def close(self):self.handle.close()
 def flush(self):self.handle.flush()

class HeaderSocket:
 def __init__(self,sock,deadline):self.sock=sock;self.deadline=deadline
 def makefile(self,*args,**kwargs):return HeaderReadBudget(self.sock.makefile(*args,**kwargs),self.sock,self.deadline)
 def __getattr__(self,name):return getattr(self.sock,name)

def fail(code,message):raise DigestError(code,message)
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()

def normalize_url(raw):
 if not isinstance(raw,str) or not raw.strip():fail('invalid_url','请输入HTTP或HTTPS网址。')
 if any(ord(c)<32 or ord(c)==127 for c in raw):fail('invalid_url','网址不能含控制字符。')
 value=raw.strip()
 if '://' not in value:value='https://'+value
 try:
  p=urllib.parse.urlsplit(value);port=p.port
 except ValueError:fail('invalid_url','主机名、括号或端口格式错误。')
 if p.scheme not in ('http','https') or not p.hostname:fail('invalid_url','仅支持HTTP和HTTPS网址。')
 if p.username is not None or p.password is not None:fail('invalid_url','网址不能包含登录凭据。')
 host=p.hostname
 try:host=str(ipaddress.ip_address(host))
 except ValueError:
  try:host=host.rstrip('.').encode('idna').decode('ascii').lower()
  except UnicodeError:fail('invalid_url','域名无法转换为IDNA。')
  labels=host.split('.')
  if len(host)>253 or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?',x) for x in labels):fail('invalid_url','域名标签或长度不合法。')
 if not host or '%' in host or (port is not None and not 1<=port<=65535):fail('invalid_url','主机或端口不合法。')
 netloc='['+host+']' if ':' in host else host
 if port is not None and port!=(443 if p.scheme=='https' else 80):netloc+=':'+str(port)
 path=urllib.parse.quote(p.path or '/',safe="/%:@!$&'()*+,;=-._~")
 query=urllib.parse.quote(p.query,safe="%=&/:?@!$'()*+,;~-._")
 return urllib.parse.urlunsplit((p.scheme,netloc,path,query,''))

def resolve(url,allow_private=False,deadline=None):
 p=urllib.parse.urlsplit(url);port=p.port or (443 if p.scheme=='https' else 80)
 if deadline is None:
  try:rows=socket.getaddrinfo(p.hostname,port,type=socket.SOCK_STREAM)
  except OSError:fail('dns_error','目标主机解析失败。')
 else:
  result=queue.Queue(maxsize=1)
  def lookup():
   try:result.put((True,socket.getaddrinfo(p.hostname,port,type=socket.SOCK_STREAM)))
   except OSError:result.put((False,None))
  threading.Thread(target=lookup,daemon=True).start()
  try:success,rows=result.get(timeout=max(0,deadline-time.monotonic()))
  except queue.Empty:fail('dns_timeout','DNS查询超过本次请求总时间；未连接目标。')
  if not success:fail('dns_error','目标主机解析失败。')
 if not rows:fail('dns_error','目标没有可用地址。')
 for row in rows:
  addr=ipaddress.ip_address(row[4][0]);check=addr.ipv4_mapped if isinstance(addr,ipaddress.IPv6Address) and addr.ipv4_mapped else addr
  if check.is_unspecified or check.is_multicast:fail('address_error','不连接未指定或组播地址。')
  if not allow_private and not check.is_global:fail('private_address','目标含非公网地址；自有内网站点须明确指定--allow-private。')
 return p,rows[0]

def cookie_check(value,index):
 result={'index':index,'value_redacted':True,'parse_status':'unparsed','cookies':[]}
 try:
  c=SimpleCookie();c.load(value)
 except CookieError:c=SimpleCookie()
 if not c:return result
 result['parse_status']='parsed'
 for name,m in c.items():
  same=m['samesite'];issues=[]
  if same and same.lower() not in ('strict','lax','none'):issues.append('SameSite值不在Strict/Lax/None中。')
  if same.lower()=='none' and not bool(m['secure']):issues.append('SameSite=None未同时声明Secure。')
  if name.startswith('__Secure-') and not bool(m['secure']):issues.append('__Secure-前缀未声明Secure。')
  if name.startswith('__Host-') and (not bool(m['secure']) or m['domain'] or m['path']!='/'):issues.append('__Host-前缀条件未同时满足。')
  result['cookies'].append({'name':name,'secure':bool(m['secure']),'httponly':bool(m['httponly']),'samesite':same or None,'issues':issues})
 return result

def redact_pair(name,value):
 low=name.lower()
 if low=='set-cookie':
  c=cookie_check(value,0)
  return '; '.join(x['name']+'=[已隐藏Cookie值]' for x in c['cookies']) or '[无法解析的Cookie值已隐藏]'
 if any(w in low for w in ('authorization','api-key','apikey','token','secret','session')):return '[可能含敏感值，已隐藏]'
 return value

def analyze(pairs,url):
 groups={};cookie=[];safe=[]
 for i,(name,value) in enumerate(pairs,1):
  if not TOKEN.fullmatch(name) or any(ord(c)<32 and c!='\t' or ord(c)==127 for c in value):fail('invalid_header','响应头名称或值包含非法控制字符。')
  groups.setdefault(name.lower(),[]).append(value)
  if name.lower()=='set-cookie':cookie.append(cookie_check(value,i))
  safe.append([name,redact_pair(name,value)])
 checks=[]
 for name,desc in SECURITY:
  values=groups.get(name.lower(),[]);nonempty=any(v.strip() for v in values);issues=[]
  if values and not nonempty:issues.append('返回了空值，不能计作有效非空配置。')
  if name=='Strict-Transport-Security' and nonempty:
   if urllib.parse.urlsplit(url).scheme!='https':issues.append('HTTP响应中的HSTS不会建立浏览器HSTS策略。')
   ages=[re.findall(r'(?:^|;)\s*max-age\s*=\s*([0-9]+)\s*(?=;|$)',v,re.I) for v in values]
   if len(values)!=1 or len(ages[0])!=1:issues.append('HSTS重复或max-age写法异常，须人工核对。')
   elif set(ages[0][0])=={'0'}:issues.append('max-age=0表示清除该主机HSTS策略。')
  if name=='X-Content-Type-Options' and nonempty and (len(values)!=1 or values[0].strip().lower()!='nosniff'):issues.append('值未明确为单一nosniff。')
  if name=='X-Frame-Options' and nonempty and (len(values)!=1 or values[0].strip().upper() not in ('DENY','SAMEORIGIN')):issues.append('值重复或不是DENY/SAMEORIGIN，须核对兼容性。')
  if name=='Content-Security-Policy' and len(values)>1:issues.append('返回多个CSP策略，需按多个策略共同生效理解。')
  if name=='X-XSS-Protection' and values:issues.append('已废弃字段；存在不代表现代浏览器保护。')
  checks.append({'header':name,'returned':bool(values),'nonempty':nonempty,'values':values,'explanation':desc,'issues':issues})
 return {'header_pairs':safe,'security_checks':checks,'nonempty_security_header_count':sum(x['nonempty'] for x in checks),'security_header_total':9,'cookie_checks':cookie,'info':[[n,groups[n.lower()]] for n in INFO if n.lower() in groups],'cache':[[n,groups[n.lower()]] for n in CACHE if n.lower() in groups]}

def one_request(url,method,timeout,allow_private):
 deadline=time.monotonic()+timeout
 p=urllib.parse.urlsplit(url);proxy=None
 if SYSTEM_PROXY:
  configured=urllib.request.getproxies().get(p.scheme)
  if not configured:fail('proxy_configuration','该协议没有已有系统代理；未自动改用直连。')
  proxy_url=normalize_url(configured if '://' in configured else 'http://'+configured)
  proxy=urllib.parse.urlsplit(proxy_url)
  if proxy.scheme!='http':fail('proxy_configuration','当前代理选项仅支持已配置的HTTP代理，不接受额外代理或登录凭据。')
  try:
   target_ip=ipaddress.ip_address(p.hostname)
   if not allow_private and not target_ip.is_global:fail('private_address','代理模式不允许未明确授权的非公网IP目标。')
  except ValueError:
   if not allow_private and (p.hostname=='localhost' or p.hostname.endswith(('.localhost','.local','.internal'))):fail('private_address','代理模式不允许未明确授权的本地目标名称。')
  _,row=resolve(proxy_url,True,deadline)
 else:p,row=resolve(url,allow_private,deadline)
 family,kind,proto,_,address=row;sock=None;conn=None;started=utc()
 def remaining():
  left=deadline-time.monotonic()
  if left<=0:fail('request_deadline','DNS、连接、TLS和读取头的总时间超过上限。')
  return left
 try:
  sock=socket.socket(family,kind,proto);sock.settimeout(remaining());sock.connect(address)
  sock.settimeout(remaining())
  proxy_connects=0
  if proxy and p.scheme=='https':
   authority=('['+p.hostname+']' if ':' in p.hostname else p.hostname)+':'+str(p.port or 443)
   request=('CONNECT '+authority+' HTTP/1.1\r\nHost: '+authority+'\r\nUser-Agent: '+UA+'\r\n\r\n').encode('ascii')
   sock.sendall(request)
   tunnel=http.client.HTTPResponse(HeaderSocket(sock,deadline),method='CONNECT');tunnel.begin();status=tunnel.status;tunnel.close()
   if status!=200:fail('proxy_denied','已有代理拒绝建立连接；未添加身份或重复尝试。')
   proxy_connects=1;sock.settimeout(remaining())
  if p.scheme=='https':sock=ssl.create_default_context().wrap_socket(sock,server_hostname=p.hostname)
  sock.settimeout(remaining())
  conn=http.client.HTTPConnection(p.hostname,p.port or (443 if p.scheme=='https' else 80),timeout=timeout);conn.sock=HeaderSocket(sock,deadline)
  path=p.path or '/'
  if p.query:path+='?'+p.query
  if proxy and p.scheme=='http':path=url
  conn.request(method,path,headers={'User-Agent':UA,'Accept':'*/*','Connection':'close','Host':p.netloc})
  response=conn.getresponse();pairs=response.getheaders()
  total=sum(len(n.encode('latin1'))+len(v.encode('latin1'))+4 for n,v in pairs)
  if total>LIMIT:fail('header_limit','响应头总长度超过128KB。')
  raw_digest=hashlib.sha256(json.dumps(pairs,ensure_ascii=False,separators=(',',':')).encode('utf-8')).hexdigest()
  data={'url':url,'method':method,'status':response.status,'reason':response.reason,'started_at':started,'checked_at':utc(),'peer_ip':address[0],'header_pair_count':len(pairs),'header_pairs_sha256':raw_digest,'hash_representation':'UTF8 JSON解析后完整头对序列，非线上原字节','body_bytes_read':0}
  data.update(network_mode='existing_system_proxy' if proxy else 'direct',proxy_connect_requests=proxy_connects,tls_verified=p.scheme=='https',address_validation='已有系统代理转发；上游解析地址未独立验证，目标证书仍校验' if proxy else '全部本机DNS地址已核且固定连接地址')
  data.update(analyze(pairs,url));response.close()
  return data
 except DigestError:raise
 except ssl.SSLCertVerificationError:fail('tls_certificate','TLS证书校验失败；未跳过校验或改用HTTP。')
 except (OSError,http.client.HTTPException,UnicodeError):fail('network_error','读取目标响应头失败；未自动重复网络请求。')
 finally:
  if conn:conn.close()
  elif sock:sock.close()

def collect(url,method='HEAD',timeout=20,allow_private=False,transport=one_request):
 normalized=normalize_url(url)
 if method not in ('HEAD','GET') or not isinstance(timeout,int) or isinstance(timeout,bool) or not 1<=timeout<=60:fail('invalid_parameters','方法须HEAD或GET，超时须1至60整数秒。')
 history=[];seen=set();current=normalized;actual_method=method;fallback=False;redirects=0;warnings=[]
 def abort(code,message):
  e=DigestError(code,message);e.partial_response_chain=list(history);e.failed_request={'url':current,'method':actual_method};raise e
 while True:
  identity=(current,actual_method)
  if identity in seen:abort('redirect_loop','重定向形成循环；未继续访问。')
  seen.add(identity)
  try:item=transport(current,actual_method,timeout,allow_private)
  except DigestError as e:abort(e.code,str(e))
  history.append(item)
  if actual_method=='HEAD' and item['status'] in (400,403,405,501) and not fallback:
   fallback=True;actual_method='GET'
   warnings.append('为保留原功能，HEAD收到400/403/405/501后对同地址仅作一次GET尝试；这些状态不都表示方法不支持，保留首个错误响应，不改变UA或携带凭据。')
   continue
  locations=[v for n,v in item['header_pairs'] if n.lower()=='location']
  if item['status'] in (301,302,303,307,308) and locations:
   if len(locations)!=1:abort('redirect_error','重定向Location重复，未猜测目标。')
   if redirects>=5:abort('redirect_limit','超过5次重定向；未继续访问。')
   try:next_url=normalize_url(urllib.parse.urljoin(current,locations[0]))
   except DigestError as e:abort(e.code,str(e))
   if urllib.parse.urlsplit(current).scheme=='https' and urllib.parse.urlsplit(next_url).scheme=='http':warnings.append('目标重定向降级到HTTP；该跳不具备HTTPS传输保护。')
   current=next_url;redirects+=1;continue
  break
 return {'tool':'网站响应头与安全配置检查','version':VERSION,'target':normalized,'final_url':current,'requested_method':method,'method':actual_method,'status':history[-1]['status'],'error_response':history[-1]['status']>=400,'checked_at':history[-1]['checked_at'],'request_count':len(history),'response_chain':history,'final_response':history[-1],'fallback_used':fallback,'redirect_count':redirects,'warnings':warnings,'source':'实际目标站点逐次HTTP响应头；无页面正文读取','interpretation':'9项数字为非空安全字段数量，不是安全分数。缺项不等于可利用漏洞，有项不等于有效保护。Cookie值已隐藏，策略需结合业务人工核对。'}

def render(result):
 esc=markdown_text;f=result['final_response']
 lines=['# 网站响应头与安全配置检查','',f"- 目标：{esc(result['target'])}",f"- 最终地址：{esc(result['final_url'])}",f"- 实际方法：{esc(result['method'])}；共{result['request_count']}次请求，读取正文0字节",f"- 状态：{result['status']} {esc(f['reason'])}"+('（错误应答）' if result['error_response'] else ''),f"- 查询时间：{esc(result['checked_at'])}",'','## 基本信息','']
 lines.extend('- '+esc(n)+'：'+esc(' / '.join(v)) for n,v in f['info'])
 if not f['info']:lines.append('未返回所列基本信息头。')
 lines+=['','## 缓存相关头','']
 lines.extend('- '+esc(n)+'：'+esc(' / '.join(v)) for n,v in f['cache'])
 if not f['cache']:lines.append('未返回所列7项缓存相关头。')
 lines+=['','## 九项安全响应头','',f"非空字段：{f['nonempty_security_header_count']}/9。此数字不是安全分数。",'','| 响应头 | 状态及全部值 | 作用与需核对项 |','| --- | --- | --- |']
 for c in f['security_checks']:
  value='无' if not c['returned'] else ('返回空值' if not c['nonempty'] else '有：'+' / '.join(c['values']))
  lines.append('| '+esc(c['header'])+' | '+esc(value)+' | '+esc(c['explanation']+' '.join(c['issues']))+' |')
 lines+=['','## Cookie安全属性','']
 for item in f['cookie_checks']:
  if not item['cookies']:lines.append('- 第'+str(item['index'])+'个头：Cookie格式无法解析，值已隐藏；不推断属性。')
  for c in item['cookies']:lines.append('- '+esc(c['name'])+'：Secure='+str(c['secure'])+'，HttpOnly='+str(c['httponly'])+'，SameSite='+esc(c['samesite'] or '未声明')+'。'+esc(' '.join(c['issues'])))
 if not f['cookie_checks']:lines.append('响应未返回Set-Cookie。')
 lines+=['','## 完整请求记录与响应头','']
 for i,item in enumerate(result['response_chain'],1):
  lines+=['### 请求'+str(i),'- '+esc(item['method']+' '+item['url'])+'；HTTP '+str(item['status']),'- 取得时间：'+esc(item['checked_at']),'- 网络方式：'+esc(item.get('network_mode','未记录'))+'；'+esc(item.get('address_validation','未记录')),'- 代理CONNECT次数：'+str(item.get('proxy_connect_requests',0)),'- 完整头对序列SHA256：'+item['header_pairs_sha256'],'']
  lines.extend('- '+esc(n)+'：'+esc(v) for n,v in item['header_pairs'])
 lines+=['','## 说明','']+['- '+esc(w) for w in result['warnings']]+['- '+esc(result['interpretation']),'- '+esc(result['source'])]
 return '\n'.join(lines)+'\n'

def preflight(path):
 if path is None:return
 p=Path(path)
 if p.exists() or p.is_symlink():fail('output_exists','输出文件已存在，请选择新文件名。')
 if not p.parent.is_dir():fail('output_path','输出父目录不存在。')

def main():
 parser=argparse.ArgumentParser(description='网站响应头、缓存与9项安全字段检查；不读取正文。')
 parser.add_argument('url');parser.add_argument('--method',choices=['HEAD','GET'],default='HEAD');parser.add_argument('--timeout',type=int,default=20)
 parser.add_argument('--json',action='store_true');parser.add_argument('-o','--output');parser.add_argument('--allow-private',action='store_true',help='明确授权自有内网站点时使用；不允许组播或未指定地址')
 parser.add_argument('--system-proxy',action='store_true',help='明确使用已配置的系统HTTP代理；HTTPS仍校验证书，代理上游地址不等于独立公网DNS验证')
 args=parser.parse_args()
 global SYSTEM_PROXY
 SYSTEM_PROXY=args.system_proxy
 try:
  preflight(args.output);url=normalize_url(args.url)
  if not 1<=args.timeout<=60:fail('invalid_parameters','超时须1至60整数秒。')
  state=Path(os.environ.get('LOCALAPPDATA') or str(Path.home()))/'SJAI-WebsiteHeaderCheck';state.mkdir(parents=True,exist_ok=True)
  with exclusive_lock(state/'rate.lock',wait_seconds=35):
   path=state/'rate.json';now=time.time();prior=0
   if path.exists():
    try:
     value=json.loads(bounded_read(path,4096));prior=value['started_at']
     if not isinstance(prior,(int,float)) or isinstance(prior,bool) or not 0<=prior<=now+60:fail('state_error','本地节流时间异常。')
    except (ValueError,KeyError,TypeError):fail('state_error','本地节流记录损坏。')
   wait=prior+1.2-now
   if wait>5:fail('state_error','本地节流时间位于未来，请核对系统时钟。')
   if wait>0:time.sleep(wait)
   atomic_replace(path,json.dumps({'started_at':time.time()}).encode('utf-8'))
   result=collect(url,args.method,args.timeout,args.allow_private)
  output=json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2)+'\n' if args.json else render(result)
  if args.output:write_new_output(args.output,output)
  sys.stdout.write(output);return 0
 except DigestError as e:
  error={'error':e.code,'message':str(e),'report_complete':False,'partial_response_chain':getattr(e,'partial_response_chain',[]),'failed_request':getattr(e,'failed_request',None)}
  text=json.dumps(error,ensure_ascii=False,allow_nan=False,indent=2)+'\n'
  if args.output and hasattr(e,'partial_response_chain'):
   try:write_new_output(args.output,text)
   except DigestError:pass
  sys.stderr.write(text);return 1
 except OSError:
  sys.stderr.write(json.dumps({'error':'local_io','message':'本地状态或输出读写失败；未覆盖旧文件。','report_complete':False},ensure_ascii=False)+'\n');return 1

if __name__=='__main__':
 if hasattr(sys.stdout,'reconfigure'):sys.stdout.reconfigure(encoding='utf-8');sys.stderr.reconfigure(encoding='utf-8')
 raise SystemExit(main())

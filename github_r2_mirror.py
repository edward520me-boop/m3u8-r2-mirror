#!/usr/bin/env python3
import hashlib,mimetypes,os,re,tempfile,urllib.parse,urllib.request
from pathlib import Path
import boto3
from botocore.config import Config
URI_RE=re.compile(r'URI=("([^"]+)"|([^,]+))',re.I)
BAD=re.compile(r'[<>:"/\\|?*\x00-\x1f]')
def norm(u):
 u=u.strip().replace(r'https\://','https://').replace(r'http\://','http://')
 if not u.startswith(('http://','https://')): raise ValueError('invalid URL')
 return u
def safe(v,d='unknown'):
 v=BAD.sub('_',str(v or '')).strip(' ._'); return (re.sub(r'\s+',' ',v) or d)[:100]
def ctype(u):
 p=urllib.parse.urlsplit(u).path.lower()
 if p.endswith('.m3u8'): return 'application/vnd.apple.mpegurl'
 if p.endswith('.ts'): return 'video/mp2t'
 if p.endswith('.m4s'): return 'video/iso.segment'
 return mimetypes.guess_type(p)[0] or 'application/octet-stream'
class Mirror:
 def __init__(self,prefix):
  endpoint=os.getenv('R2_ENDPOINT') or f"https://{os.environ['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com"
  self.s3=boto3.client('s3',endpoint_url=endpoint,aws_access_key_id=os.environ['R2_ACCESS_KEY_ID'],aws_secret_access_key=os.environ['R2_SECRET_ACCESS_KEY'],region_name='auto',config=Config(signature_version='s3v4',retries={'max_attempts':8,'mode':'adaptive'}))
  self.bucket=os.environ['R2_BUCKET']; self.base=os.environ['R2_PUBLIC_BASE_URL'].rstrip('/'); self.root=prefix.strip('/'); self.cache={}; self.stats={'playlists':0,'assets':0,'bytes':0}
 def public(self,k): return f"{self.base}/{urllib.parse.quote(k,safe='/')}"
 def request(self,u):
  h={'User-Agent':'Mozilla/5.0 Chrome/131.0','Accept':'*/*'}
  if os.getenv('SOURCE_REFERER'): h['Referer']=os.environ['SOURCE_REFERER']
  return urllib.request.urlopen(urllib.request.Request(u,headers=h),timeout=90)
 def key(self,folder,u,ext='.bin'):
  e=Path(urllib.parse.urlsplit(u).path).suffix.lower()
  if not e or len(e)>12: e=ext
  return f"{self.root}/{folder}/{hashlib.sha256(u.encode()).hexdigest()[:24]}{e}"
 def asset(self,u):
  if u in self.cache:return self.cache[u]
  k=self.key('assets',u); print('[asset]',u,flush=True)
  with self.request(u) as r,tempfile.SpooledTemporaryFile(max_size=32*1024*1024) as f:
   n=0
   while True:
    b=r.read(1024*1024)
    if not b:break
    f.write(b);n+=len(b)
   f.seek(0);self.s3.upload_fileobj(f,self.bucket,k,ExtraArgs={'ContentType':ctype(u)})
  self.cache[u]=k;self.stats['assets']+=1;self.stats['bytes']+=n;return k
 def playlist(self,u,root=False):
  if u in self.cache:return self.cache[u]
  k=f'{self.root}/index.m3u8' if root else self.key('playlists',u,'.m3u8');self.cache[u]=k
  print('[playlist]',u,flush=True)
  with self.request(u) as r:raw=r.read()
  try:t=raw.decode('utf-8-sig')
  except UnicodeDecodeError:t=raw.decode('latin1')
  if '#EXTM3U' not in t[:512]:raise ValueError('source is not M3U8')
  out=[]
  for line in t.splitlines():
   s=line.strip()
   if not s:out.append(line);continue
   a=URI_RE.search(line) if s.startswith('#') else None
   if a:
    ref=(a.group(2) or a.group(3)).strip();absu=urllib.parse.urljoin(u,ref);target=self.playlist(absu) if '.m3u8' in urllib.parse.urlsplit(absu).path.lower() else self.asset(absu);out.append(line[:a.start()]+f'URI="{self.public(target)}"'+line[a.end():]);continue
   if s.startswith('#'):out.append(line);continue
   absu=urllib.parse.urljoin(u,s);target=self.playlist(absu) if '.m3u8' in urllib.parse.urlsplit(absu).path.lower() else self.asset(absu);out.append(self.public(target))
  body=('\n'.join(out)+'\n').encode();self.s3.put_object(Bucket=self.bucket,Key=k,Body=body,ContentType='application/vnd.apple.mpegurl');self.stats['playlists']+=1;self.stats['bytes']+=len(body);return k

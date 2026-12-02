#!/usr/bin/env python3
import csv,json,os,re,time
from pathlib import Path
from github_r2_mirror import Mirror,norm,safe
URL_RE=re.compile(r'https?://\S+?\.m3u8(?:\?\S*)?',re.I)
def parse_file(path):
 rows=[];pending=''
 for raw in Path(path).read_text(encoding='utf-8-sig',errors='replace').splitlines():
  line=raw.strip().replace(chr(92)+':', ':')
  if not line:continue
  found=list(URL_RE.finditer(line))
  if not found:
   if '#genre#' not in line.lower():pending=(pending+' '+line).strip()
   continue
  for m in found:
   label=line[:m.start()].strip(' ,，\t') or pending or f'video-{len(rows)+1}'
   label=re.sub(r'#genre#.*$','',label,flags=re.I).strip()
   cat='uncategorized';cm=re.search(r'[（(]([^()（）]+)[）)]\s*$',label)
   if cm:cat=cm.group(1).strip();label=label[:cm.start()].strip()
   rows.append({'name':label or f'video-{len(rows)+1}','category':cat,'episode':'main','url':norm(m.group(0))});pending=''
 unique={}
 for r in rows:unique.setdefault(r['url'],r)
 return list(unique.values())
def main():
 path=os.getenv('INPUT_FILE','test.txt');prefix=os.getenv('R2_PREFIX','videos');rows=parse_file(path)
 if not rows:raise SystemExit('No M3U8 URLs found')
 Path('reports').mkdir(exist_ok=True);results=[]
 for i,r in enumerate(rows,1):
  start=time.time();print(f"[{i}/{len(rows)}] {r['name']}",flush=True)
  try:
   root='/'.join([prefix,safe(r['category'],'uncategorized'),safe(r['name'],'video'),safe(r['episode'],'main')]);m=Mirror(root);m.s3.head_bucket(Bucket=m.bucket);key=m.playlist(r['url'],True)
   result={**r,'status':'success','r2_key':key,'playback_url':m.public(key),'stats':m.stats,'error':''}
  except Exception as e:result={**r,'status':'failed','r2_key':'','playback_url':'','stats':{},'error':f'{type(e).__name__}: {e}'}
  result['seconds']=round(time.time()-start,2);results.append(result);Path('reports/results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
 fields=['name','category','episode','url','status','r2_key','playback_url','seconds','error']
 with open('reports/results.csv','w',encoding='utf-8-sig',newline='') as f:w=csv.DictWriter(f,fieldnames=fields,extrasaction='ignore');w.writeheader();w.writerows(results)
 ok=sum(r['status']=='success' for r in results)
 summary={'total':len(results),'successful':ok,'failed':len(results)-ok}
 Path('reports/summary.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
 print(json.dumps(summary),flush=True)
if __name__=='__main__':main()

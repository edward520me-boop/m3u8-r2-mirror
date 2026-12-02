import os,re,json,csv,sys
from pathlib import Path
from github_r2_mirror import Mirror,norm,safe
rows=[]
for line in Path(os.getenv('INPUT_FILE','test.txt')).read_text(encoding='utf-8-sig').splitlines():
 line=line.replace(chr(92)+':',':').strip()
 m=re.search(r'https?://\S+',line)
 if not m:continue
 label=line[:m.start()].strip(' ,，');cat='uncategorized'
 c=re.search(r'[（(]([^()（）]+)[）)]$',label)
 if c:cat=c.group(1);label=label[:c.start()].strip()
 rows.append({'name':label,'category':cat,'url':norm(m.group())})
Path('reports').mkdir(exist_ok=True)
results=[]
for r in rows:
 try:
  mirror=Mirror('/'.join([os.getenv('R2_PREFIX','videos'),safe(r['category']),safe(r['name']),'main']))
  mirror.s3.head_bucket(Bucket=mirror.bucket)
  key=mirror.playlist(r['url'],True)
  result={**r,'status':'success','playback_url':mirror.public(key),'stats':mirror.stats}
 except Exception as e:result={**r,'status':'failed','error':str(e)}
 print(json.dumps(result,ensure_ascii=False),flush=True)
 results.append(result)
 Path('reports/results.json').write_text(json.dumps(results,ensure_ascii=False,indent=2),encoding='utf-8')
failed=sum(x['status']=='failed' for x in results)
print({'total':len(results),'failed':failed})
sys.exit(1 if failed or not rows else 0)

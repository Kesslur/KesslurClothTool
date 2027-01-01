"""Read the public documentation index and its pages for internal feature research.
Raw reference pages stay in build/; the delivered audit contains our own findings.
"""
from pathlib import Path
import concurrent.futures,datetime,hashlib,json,re,time,urllib.request
ROOT=Path(__file__).resolve().parents[1];folder=ROOT/'build/dct-docs-research';folder.mkdir(parents=True,exist_ok=True)
def get(url):
 request=urllib.request.Request(url,headers={'User-Agent':'KesslurClothTool-documentation-review/1.0','Accept':'text/markdown, text/plain;q=0.9, text/html;q=0.5'})
 with urllib.request.urlopen(request,timeout=35)as response:return response.read().decode('utf-8','replace')
index=get('https://docs.gta.clothing/llms.txt');(folder/'index.txt').write_text(index,encoding='utf-8');entries=re.findall(r'^- \[(.*?)\]\((https://docs\.gta\.clothing/[^)]+)\)',index,re.M)
def fetch(entry):
 title,url=entry;name=hashlib.sha256(url.encode()).hexdigest()[:16]+'.md';target=folder/name
 try:
  if target.exists():text=target.read_text('utf-8')
  else:
   try:text=get(url)
   except Exception:text=get(url.removesuffix('.md'))
   target.write_text(text,encoding='utf-8')
  headings=[line.strip()for line in text.splitlines()if line.startswith('#')]
  paragraphs=[line.strip()for line in text.splitlines()if len(line)>75 and not line.startswith(('>','<figure','{%','<img','http'))]
  return {'title':title,'url':url,'file':name,'status':'read','characters':len(text),'sha256':hashlib.sha256(text.encode()).hexdigest(),'headings':headings,'extract':paragraphs[:3]}
 except Exception as error:return {'title':title,'url':url,'status':'failed','error':str(error)}
with concurrent.futures.ThreadPoolExecutor(max_workers=5)as executor:rows=list(executor.map(fetch,entries))
report={'retrievedAtUTC':datetime.datetime.now(datetime.timezone.utc).isoformat(),'index':'https://docs.gta.clothing/llms.txt','pages':rows};(folder/'coverage.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
for start in range(0,len(rows),18):
 chunk=rows[start:start+18];out=[]
 for row in chunk:out.append(row['title']+' | '+row['status']+' | '+row['url']+'\n'+'; '.join(row.get('headings',[]))+'\n'+' '.join(row.get('extract',[]))[:1100]+'\n')
 (folder/('review-'+str(start//18+1)+'.txt')).write_text('\n'.join(out),encoding='utf-8')
print(json.dumps({'indexed':len(entries),'read':sum(r['status']=='read'for r in rows),'failed':[r for r in rows if r['status']!='read']}))

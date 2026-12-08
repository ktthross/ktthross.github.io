# Collects every album year-end list per year from yearendlists.com into lists_<year>.json (cached, 1 request per 1.2s).
import re,sys,time,json,html,subprocess,os
B='https://www.yearendlists.com'
os.makedirs('cache',exist_ok=True)
def get(path):
    f='cache/'+re.sub(r'[^a-zA-Z0-9]','_',path)+'.html'
    if not os.path.exists(f) or os.path.getsize(f)<2000:
        for attempt in range(3):
            subprocess.run(['curl','-s','-L','-A','album-list-script/1.0','--max-time','40','-o',f,B+path])
            time.sleep(1.2)
            if os.path.exists(f) and os.path.getsize(f)>=2000: break
            time.sleep(10)
    return open(f,encoding='utf-8',errors='replace').read() if os.path.exists(f) else ''
def txt(x): return html.unescape(re.sub(r'<.*?>','',x)).strip()
def year(y):
    posts=[];p=1
    while True:
        s=get(f'/category/{y}-albums'+('' if p==1 else f'/page/{p}'))
        main=s[s.find('class="content"'):]
        new=[x for x in dict.fromkeys(re.findall(rf'href="(/{y}/[^"]+)"',main)) if x not in posts]
        if not new: break
        posts+=new
        if f'/category/{y}-albums/page/{p+1}' not in s: break
        p+=1
    out=[];bad=[]
    for path in posts:
        s=get(path)
        c=s[s.find('id="content-posts-show"'):]
        try:
            cat=txt(re.search(r'class="category">(.*?)</div>',c,re.S).group(1))
            if 'Music' not in cat: continue
            h2=txt(re.search(r'<h2>(.*?)</h2>',c,re.S).group(1))
            pub=txt(re.search(r'class="published">(.*?)</div>',c,re.S).group(1))
        except AttributeError:
            bad.append(path); continue
        src=re.search(r'href="([^"]+)" class="post_title"',c)
        body=c[c.find('post-body'):]
        m=re.search(r'<(ol|ul)>(.*?)</\1>',body,re.S)
        items=[]
        if m:
            for v,li in re.findall(r'<li(?: value="(\d+)")?>(.*?)</li>',m.group(2),re.S):
                a=re.search(r'class="album-artist">(.*?)</div>',li,re.S); t=re.search(r'class="album-title">(.*?)</div>',li,re.S)
                items.append({'rank':int(v) if v else None,'artist':txt(a.group(1)) if a else '','title':txt(t.group(1)) if t else txt(li),'album_id':(re.findall(r'href="/albums/([^"]+)"',li) or [''])[0],'artist_ids':re.findall(r'href="/artists/([^"]+)"',li)})
        out.append({'year':y,'list':h2,'published':pub,'source':src.group(1) if src else None,'page':B+path,'ranked':(m.group(1)=='ol') if m else None,'items':items})
    json.dump(out,open(f'lists_{y}.json','w'),ensure_ascii=False,indent=1)
    print(y,'category pages',p,'posts',len(posts),'music lists',len(out),'items',sum(len(o['items']) for o in out),'unparsed',len(bad),bad[:3],flush=True)
    return len(posts)
empty=0
for y in range(int(sys.argv[1]),int(sys.argv[2])-1,-1):
    n=year(y)
    empty=empty+1 if n==0 else 0
    if empty>=3: print('three empty years in a row, stopping at',y,flush=True); break
print('DONE',flush=True)

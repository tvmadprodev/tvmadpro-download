#!/usr/bin/env python3
"""Monitor technical DVB facts. Do not publish unverified changes to receiver lists."""
import datetime, json, pathlib, re, urllib.request
P=pathlib.Path(__file__).resolve().parent
URL='https://raw.githubusercontent.com/openatv/enigma2-plugin-settings-defaultsat/master/etc/enigma2/lamedb'
GROUPS=('Polska Full','Bajki','Filmy','Sport','Muzyka','Wiadomości','Ultra HD','Polska FTA','FTA 13E')
def load(name): return json.loads((P/name).read_text())
def save(name,obj): (P/name).write_text(json.dumps(obj,ensure_ascii=False,sort_keys=True,indent=2)+'\n')
def norm(s):return ':'.join('%x'%int(x,16) for x in s.split(':'))
def parse(raw):
    l=raw.splitlines(); t={};s={}
    if not l or l[0]!='eDVB services /4/':raise ValueError('Unknown source format')
    i=l.index('transponders')+1
    while l[i]!='end':
        if l[i+2]!='/':raise ValueError('Invalid transponder')
        t[norm(l[i])]=l[i+1].strip().replace(' ',':',1);i+=3
    i=l.index('services')+1
    while l[i]!='end':
        p=l[i].split(':');k=norm(':'.join(p[:4]));tp=':'.join(k.split(':')[1:]);v=l[i+2]
        if int(p[1],16)>>16==130 and int(p[4]) in (1,17,22,24,25,27,31,32,195) and tp in t:
            m=re.search(r'(?:^|,)p:([^,]*)',v)
            s[k]=[int(p[4]),l[i+1],m.group(1) if m else '',bool(re.search(r'(?:^|,)C:',v)),t[tp]]
        i+=3
    if not 500<=len(s)<=2000:raise ValueError('Incomplete source')
    return s
def groups(v):
    typ,name,provider,ca,tp=v;n=name.casefold();p=provider.casefold();g=[]
    pl=bool(re.search(r'polsat|canal\+|^nc\+|poland|polska|^tvp',p+' '+n))
    if pl:
        g.append(GROUPS[0])
        for i,pat in [(1,r'disney|nick|baj|abc|cartoon|minimini|teletoon|cbeebies'),(2,r'film|cinema|hbo|serial|axn|skyshowtime|warner|sci.?fi'),(3,r'sport|eurosport|eleven|fight|golf'),(4,r'music|muzyka|eska|nuta|4fun|mtv|polo'),(5,r'news|info|tvn ?24|wydarzenia|republika|wpolsce'),(6,r'4k|uhd|ultra hd')]:
            if re.search(pat,n):g.append(GROUPS[i])
        if not ca:g.append(GROUPS[7])
    if not ca:g.append(GROUPS[8])
    return g
def compare(old,new):
    out=[]
    for k in sorted(set(old)|set(new)):
        a,b=old.get(k),new.get(k)
        if a==b:continue
        gs=list(dict.fromkeys((groups(a) if a else [])+(groups(b) if b else [])))
        if not gs:continue
        typ='Dodano' if a is None else 'Usunięto' if b is None else 'Zmieniono'
        name=(a or b)[1]
        if a and b and a[1]!=b[1]:name+=' → '+b[1]
        out.append(typ+': '+name+' | '+', '.join(gs)+' | SID '+str(int(k.split(':')[0],16)))
    return out
def main():
    m=load('manifest.json');stamp=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    req=urllib.request.Request(URL,headers={'User-Agent':'ZK13E-technical-monitor/0.1'})
    with urllib.request.urlopen(req,timeout=30) as f:
        raw=f.read(2000001)
    if len(raw)>2000000:raise ValueError('Source too large')
    new=parse(raw.decode('utf-8'));old=load('observed.json')
    if abs(len(new)-len(old))>max(20,len(old)*0.08) or len(set(old)^set(new))>max(30,len(old)*0.15):raise ValueError('Mass change; keep previous snapshot')
    diff=compare(old,new)
    m['checked_utc']=stamp
    m['candidates']=list(dict.fromkeys(m.get('candidates',[])+diff))[-500:]
    m['notice']='Sprawdzono źródło OpenATV: '+stamp[:10]+'. Zmiany wymagające weryfikacji: '+str(len(m['candidates']))
    # Optional reviewed cumulative delta. Never auto-remove from a single external source.
    approved=P/'approved.json'
    if approved.is_file():
        patch=json.loads(approved.read_text());current=load('latest.json')
        if patch.get('schema')!=1 or patch.get('base')!=current['base'] or not isinstance(patch.get('revision'),str) or patch['revision']<=current['revision'] or not isinstance(patch.get('ops'),list) or len(patch['ops'])>1000:raise ValueError('Invalid reviewed delta')
        for op in patch['ops']:
            if not re.fullmatch(r'[0-9a-f]+:[0-9a-f]+:[0-9a-f]+:[0-9a-f]+',op['key']) or op['op'] not in ('rename','remove','upsert'):raise ValueError('Invalid operation')
        save('latest.json',patch);m['revision']=patch['revision'];approved.unlink()
    save('observed.json',new);save('manifest.json',m)
if __name__=='__main__':main()

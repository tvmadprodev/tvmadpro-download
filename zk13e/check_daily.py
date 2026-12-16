#!/usr/bin/env python3
"""Monitor technical DVB facts. Do not publish unverified changes to receiver lists."""
import datetime, json, pathlib, re, urllib.request, zlib, hashlib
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
def publish(d,m):
    if d.get('schema')!=1 or not isinstance(d.get('revision'),str) or d['revision']<=m['revision']:raise ValueError('Invalid or older revision')
    t,s,b=d['transponders'],d['services'],d['bouquets']
    if len(b)!=9 or not 1<=len(s)<=3000 or len(t)>500:raise ValueError('Invalid list size')
    for k,v in t.items():
        if not re.fullmatch(r'[0-9a-f]+:[0-9a-f]+:[0-9a-f]+',k) or int(k.split(':')[0],16)>>16!=130 or not re.fullmatch(r's:[0-9:,-]+',v) or int(v.split(':')[5])!=130:raise ValueError('Invalid transponder')
    for k,v in s.items():
        if not re.fullmatch(r'[0-9a-f]+:[0-9a-f]+:[0-9a-f]+:[0-9a-f]+',k) or ':'.join(k.split(':')[1:]) not in t or len(v)!=4 or v[0] not in (1,17,22,24,25,27,31,32,195) or any(not isinstance(x,str) or any(c in x for c in ('\n','\r','\x00')) for x in v[1:]) or not re.fullmatch(r'[0-9:]*',v[3]):raise ValueError('Invalid service')
    for a in b:
        if len(a)!=len(set(a)) or any(k not in s for k in a):raise ValueError('Invalid bouquet')
    if any(not set(b[i])<=set(b[0]) for i in range(1,8)) or not set(b[7])<=set(b[8]):raise ValueError('Inconsistent bouquets')
    if d['revision']=='2026-12-16-r2':
        banned={'140d:820000:5dc:13e','140e:820000:5dc:13e','140f:820000:5dc:13e','1410:820000:5dc:13e','1139:820000:2af8:71','1c97:820000:1ce8:71'}
        if banned&set(s) or s['1cbe:820000:1ce8:71'][1]!='Polsat News Polityka' or s['290c:820000:1edc:71'][1]!='Wydarzenia 24 HD' or [len(x) for x in b]!=[205,17,43,36,17,11,7,23,248]:raise ValueError('Unexpected reviewed contents')
    save('latest.json',d);m['revision']=d['revision'];m['kind']='full';m['available']=True
    m['notice']='Zatwierdzona lista '+d['revision']+' | kolejność z listy użytkownika.'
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
    # Publish only reviewed complete snapshots; retain the approved bouquet order.
    pending=P/'pending-r2.zlib'
    approved=P/'approved.json'
    if pending.is_file():
        data=zlib.decompress(pending.read_bytes())
        if hashlib.sha256(data).hexdigest()!='402313332001c383d5b621b361e1ee5175d9ebdec3abd68d100097815da4a04b':raise ValueError('Reviewed snapshot checksum mismatch')
        snapshot=json.loads(data)
        publish(snapshot,m)
        pending.unlink()
    elif approved.is_file():
        snapshot=json.loads(approved.read_text())
        publish(snapshot,m)
        approved.unlink()
    save('observed.json',new);save('manifest.json',m)
if __name__=='__main__':main()

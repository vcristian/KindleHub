import hashlib, html, io, json, re, os
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit
from zoneinfo import ZoneInfo
import requests
from PIL import Image, ImageDraw, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parent
BASE = 'https://vcristian.github.io/KindleHub/'
SESSION = requests.Session()
SESSION.headers['User-Agent'] = 'KindleHub/0.6 (https://github.com/vcristian/KindleHub)'

def get_json(url, **params):
    r = SESSION.get(url, params=params, timeout=25); r.raise_for_status(); return r.json()

def score(e):
    t = e['text'].lower()
    for weight, pattern in [(10,r'astronom|planet|scientist|discover|physics|chemistry|medicine|spacecraft|moon'),(9,r'invent|computer|technology|patent|engine|telephone'),(8,r'explor|expedition|museum|artist|music|literatur|film|paint'),(1,r'war\b|bomb|massacre|attack|assassinat|disaster'),(3,r'election|president|government|politic')]:
        if re.search(pattern,t): return weight
    return 6

def clean(s):
    return ' '.join(html.unescape(re.sub(r'<[^>]+>', ' ', s or '')).split())

def illustration(e):
    for p in e.get('pages',[])[:6]:
        u = p.get('originalimage',{}).get('source') or p.get('thumbnail',{}).get('source','')
        parts = urlsplit(u)
        if parts.hostname != 'upload.wikimedia.org' or not parts.path.startswith('/wikipedia/commons/'): continue
        bits = parts.path.split('/')
        name = unquote(bits[-2] if '/thumb/' in parts.path else bits[-1])
        try:
            data = get_json('https://commons.wikimedia.org/w/api.php',action='query',titles='File:'+name,prop='imageinfo',iiprop='url|extmetadata',iiurlwidth=1000,format='json')
            info = next(iter(data['query']['pages'].values()))['imageinfo'][0]
            m = info['extmetadata']; val=lambda k:m.get(k,{}).get('value','')
            license = val('LicenseShortName')
            if license not in ('Public domain','CC0','CC0 1.0'): continue
            url = info.get('thumburl') or info['url']
            if urlsplit(url).hostname != 'upload.wikimedia.org' or not url.startswith('https://'): continue
            with SESSION.get(url,timeout=25,stream=True) as r:
                r.raise_for_status(); b=bytearray()
                for chunk in r.iter_content(65536):
                    b.extend(chunk)
                    if len(b)>8*1024*1024: raise ValueError('Image too large')
            with Image.open(io.BytesIO(b)) as im:
                if im.width*im.height>25_000_000: continue
                pic=ImageOps.contain(ImageOps.exif_transpose(im).convert('L'),(976,440))
            return pic, {'file':name,'artist':clean(val('Artist')),'license':license,'source':info.get('descriptionurl',''),'license_url':val('LicenseUrl')}
        except (requests.RequestException,KeyError,ValueError,StopIteration,OSError): continue
    return None,None

def render(events, pic, credit, date):
    im=Image.new('L',(1072,1448),255); d=ImageDraw.Draw(im)
    def font(n,b=False): return ImageFont.truetype('DejaVuSans-Bold.ttf' if b else 'DejaVuSans.ttf',n)
    def text(x,y,s,n=30,b=False,anchor='lt'): d.text((x,y),s,font=font(n,b),fill=0,anchor=anchor)
    def block(s,x,y,width,n,maxlines):
        f=font(n); lines=[]; line=''
        for word in s.split():
            candidate=(line+' '+word).strip()
            if line and d.textlength(candidate,font=f)>width: lines.append(line); line=word
            else: line=candidate
        if line: lines.append(line)
        if len(lines)>maxlines:
            lines=lines[:maxlines]; lines[-1]+='…'
            while d.textlength(lines[-1],font=f)>width: lines[-1]=lines[-1][:-2]+'…'
        for line in lines: text(x,y,line,n); y+=n+9
        return y
    def rule(y): d.line((48,y,1024,y),fill=80,width=2)
    text(48,35,'ON THIS DAY',36,True); text(1024,40,date.strftime('%d %B'),30,anchor='rt'); rule(88)
    y=110
    if pic:
        im.paste(pic,((1072-pic.width)//2,y)); y+=pic.height+12
        artist=credit['artist'].strip()
        unknown=not artist or bool(re.fullmatch(r'(?:unknown(?: author| artist)?|anonymous|author unknown)(?:[\s.,;·/]+(?:unknown(?: author| artist)?|anonymous|author unknown))*',artist,re.I))
        label='Illustration: '+credit['license'] if unknown else 'Illustration: '+artist+' · '+credit['license']
        y=block(label,48,y,976,20,2)+14
    e=events[0]; text(48,y,str(e['year']),58,True); y+=72
    y=block(e['text'],48,y,976,32,5)+18; rule(y); y+=22
    text(48,y,'ALSO ON THIS DAY',28,True); y+=45
    for e in events[1:]:
        text(48,y,str(e['year']),30,True); y=block(e['text'],205,y,819,28,3)+17
        if y>1300: break
    rule(1370); text(48,1390,'Wikipedia · CC BY-SA 4.0 · See history credits',22); text(1024,1390,'KindleHub',22,anchor='rt')
    return im

def main():
    date=datetime.now(ZoneInfo('Europe/Bucharest'))
    url='https://en.wikipedia.org/api/rest_v1/feed/onthisday/selected/'+date.strftime('%m/%d')
    events=get_json(url)['selected']; events=sorted(events,key=score,reverse=True)
    if not events: raise RuntimeError('No events returned')
    featured=events[0]; pic=credit=None
    for e in events[:6]:
        pic,credit=illustration(e)
        if pic is not None: featured=e; break
    chosen=[featured]+[e for e in events if e is not featured][:3]
    docs=ROOT/'docs'; (docs/'api').mkdir(parents=True,exist_ok=True)
    im=render(chosen,pic,credit,date); buf=io.BytesIO(); im.save(buf,format='PNG'); b=buf.getvalue()
    filename='history_'+hashlib.sha256(b).hexdigest()[:16]+'.png'
    credits={'date':date.isoformat(),'text_source':url,'text_license':'https://creativecommons.org/licenses/by-sa/4.0/','events':[{'year':e['year'],'text':e['text'],'sources':[p.get('content_urls',{}).get('desktop',{}).get('page') for p in e.get('pages',[])]} for e in chosen],'image':credit,'modifications':'Image resized and converted to grayscale; event text may be shortened in dashboard.'}
    def write(path,b):
        tmp=path.with_name(path.name+'.tmp'); tmp.write_bytes(b); os.replace(tmp,path)
    write(docs/filename,b); write(docs/'history.png',b)
    write(docs/'history_credits.json',json.dumps(credits,ensure_ascii=False,indent=2).encode())
    write(docs/'api/history',json.dumps({'status':0,'filename':filename,'image_url':BASE+filename,'refresh_rate':3600}).encode())
    for p in docs.glob('history_*.png'):
        if p.name!=filename: p.unlink()
    print(filename, 'illustrated' if pic else 'text only')

if __name__=='__main__': main()

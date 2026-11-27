import hashlib
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
import requests
from PIL import Image, ImageDraw, ImageFont

TZ = ZoneInfo('Europe/Bucharest')
ROOT = Path(__file__).resolve().parent

def condition(c):
    if c == 0: return 'Clear'
    if c <= 2: return 'Partly cloudy'
    if c == 3: return 'Overcast'
    if c <= 48: return 'Fog'
    if c <= 57: return 'Drizzle'
    if c <= 67: return 'Rain'
    if c <= 77: return 'Snow'
    if c <= 82: return 'Showers'
    if c <= 86: return 'Snow showers'
    return 'Thunderstorms'

def render(data):
    im = Image.new('L', (1072,1448), 255)
    d = ImageDraw.Draw(im)
    def text(x,y,s,size=32,bold=False,anchor='lt'):
        f = ImageFont.truetype('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf',size)
        d.text((x,y),str(s),font=f,fill=0,anchor=anchor)
    def line(y): d.line((48,y,1024,y),fill=100,width=2)
    def icon(x,y,c):
        if c <= 2:
            d.ellipse((x-20,y-20,x+20,y+20),outline=0,width=3)
            for dx,dy in [(0,29),(0,-29),(29,0),(-29,0),(21,21),(-21,-21),(21,-21),(-21,21)]:
                d.line((x+dx*.8,y+dy*.8,x+dx*1.25,y+dy*1.25),fill=0,width=3)
        if c >= 1:
            d.ellipse((x-32,y-8,x+5,y+24),fill=255,outline=0,width=3)
            d.ellipse((x-9,y-20,x+28,y+24),fill=255,outline=0,width=3)
            d.rectangle((x-15,y+3,x+15,y+21),fill=255)
            d.line((x-16,y+24,x+14,y+24),fill=0,width=3)
        if c >= 51:
            for dx in [-18,0,18]: d.line((x+dx,y+31,x+dx-5,y+42),fill=0,width=3)
    cur,h,day = data['current'],data['hourly'],data['daily']
    now = datetime.now(TZ)
    text(48,40,'BUCHAREST',48,True); text(1024,52,now.strftime('%a, %d %b'),30,anchor='rt'); line(112)
    icon(160,205,cur['weather_code']); text(260,145,f"{cur['temperature_2m']:.0f}°C",100,True)
    text(270,260,condition(cur['weather_code']),36); text(270,310,f"Feels like {cur['apparent_temperature']:.0f}°C",30)
    idx = max(0,next((i for i,t in enumerate(h['time']) if t >= cur['time'][:13]+':00'),0))
    for x,label,val in [(48,'Humidity',f"{cur['relative_humidity_2m']}%"),(380,'Wind',f"{cur['wind_speed_10m']:.0f} km/h"),(720,'Rain chance',f"{h['precipitation_probability'][idx]}%")]:
        text(x,380,label,28); text(x,422,val,38,True)
    text(48,484,'Sunrise '+day['sunrise'][0][-5:],29); text(1024,484,'Sunset '+day['sunset'][0][-5:],29,anchor='rt'); line(535)
    text(48,560,'HOURLY FORECAST',34,True)
    for j,i in enumerate(range(idx,min(idx+12,len(h['time'])),3)):
        x=160+j*250; text(x,615,h['time'][i][-5:],29,anchor='mt'); icon(x,690,h['weather_code'][i]); text(x,750,f"{h['temperature_2m'][i]:.0f}°",38,True,'mt')
    line(805); text(48,830,'7-DAY FORECAST',34,True)
    lo=min(day['temperature_2m_min']); hi=max(day['temperature_2m_max']); span=max(hi-lo,1)
    for i,t in enumerate(day['time']):
        y=895+i*67; a=day['temperature_2m_min'][i]; b=day['temperature_2m_max'][i]
        text(48,y,datetime.fromisoformat(t).strftime('%a'),32,True); icon(230,y+13,day['weather_code'][i]); text(320,y,f"{day['precipitation_probability_max'][i]}%",28)
        text(530,y,f'{a:.0f}°',32,anchor='rt'); d.line((560,y+18,880,y+18),fill=215,width=8); d.line((560+320*(a-lo)/span,y+18,560+320*(b-lo)/span,y+18),fill=0,width=8); text(1024,y,f'{b:.0f}°',32,True,'rt')
    line(1370); text(48,1390,'Updated '+now.strftime('%d %b %H:%M'),24); text(1024,1390,'Open-Meteo',24,anchor='rt')
    return im

def main():
    r=requests.get('https://api.open-meteo.com/v1/forecast',params={'latitude':44.4268,'longitude':26.1025,'timezone':'Europe/Bucharest','forecast_days':7,'current':'temperature_2m,relative_humidity_2m,apparent_temperature,weather_code,wind_speed_10m','hourly':'temperature_2m,weather_code,precipitation_probability','daily':'weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset,precipitation_probability_max'},timeout=30)
    r.raise_for_status(); im=render(r.json())
    docs=ROOT/'docs'; (docs/'api').mkdir(parents=True,exist_ok=True)
    tmp=docs/'weather.png'; im.save(tmp); name='weather_'+hashlib.sha256(tmp.read_bytes()).hexdigest()[:16]+'.png'
    (docs/name).write_bytes(tmp.read_bytes())
    for p in docs.glob('weather_*.png'):
        if p.name != name: p.unlink()
    (docs/'api'/'weather').write_text(json.dumps({'status':0,'filename':name,'image_url':'https://vcristian.github.io/KindleHub/'+name,'refresh_rate':3600}),encoding='utf-8')

if __name__=='__main__': main()

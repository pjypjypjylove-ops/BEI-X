"""Bounded Open-Meteo adapter. Only explicit preset cities; no visitor location."""
import json, threading, time
from urllib.parse import urlencode
from urllib.request import urlopen, Request

CITIES={'37.57,126.98':'서울','35.87,128.60':'대구','36.33,126.61':'보령','35.18,129.08':'부산'}
TIMES=('auto','dawn','day','dusk','night')
WEATHERS=('auto','clear','cloud','rain','snow','fog')
DEFAULT={'time':'night','weather':'rain','city':'37.57,126.98'}

def valid_settings(v):
    return (type(v) is dict and set(v)==set(DEFAULT) and all(type(x) is str for x in v.values())
            and v['time'] in TIMES and v['weather'] in WEATHERS and v['city'] in CITIES)

def weather_type(code):
    if type(code) is not int: raise ValueError('Invalid WMO code')
    if code==0:return 'clear'
    if code in (1,2,3):return 'cloud'
    if code in (45,48):return 'fog'
    if code in (71,73,75,77,85,86):return 'snow'
    if code in (51,53,55,56,57,61,63,65,66,67,80,81,82,95,96,99):return 'rain'
    raise ValueError('Unsupported WMO code')

def fetch_weather(city):
    lat,lon=city.split(',')
    url='https://api.open-meteo.com/v1/forecast?'+urlencode({'latitude':lat,'longitude':lon,'current':'weather_code','timezone':'Asia/Seoul'})
    with urlopen(Request(url,headers={'User-Agent':'BEI-X/1.0 (personal non-commercial weather display)'}),timeout=5) as r:
        raw=r.read(65537)
    if len(raw)>65536:raise ValueError('Weather response too large')
    return weather_type(json.loads(raw)['current']['weather_code'])

class WeatherCache:
    def __init__(self,fetcher=fetch_weather,clock=time.time):
        self.fetcher=fetcher;self.clock=clock;self.lock=threading.Lock();self.entries={};self.attempts={}
    def get(self,city):
        if city not in CITIES:raise ValueError('Invalid preset city')
        # A single in-flight lookup per city; failed lookups retry no sooner than 10 min.
        now=self.clock()
        with self.lock:
            entry=self.entries.get(city);last=self.attempts.get(city,float('-inf'))
            if entry and now-entry[1]<1800:return self.response(city,entry,'cached')
            if now-last<600:return self.fallback(city,entry,now)
            self.attempts[city]=now
        try:
            typ=self.fetcher(city)
            if typ not in WEATHERS[1:]:raise ValueError('Invalid weather result')
        except Exception:
            with self.lock:return self.fallback(city,self.entries.get(city),self.clock())
        entry=(typ,self.clock())
        with self.lock:self.entries[city]=entry
        return self.response(city,entry,'live')
    def fallback(self,city,entry,now):
        if entry and now-entry[1]<=86400:return self.response(city,entry,'stale')
        return self.response(city,('cloud',None),'fallback')
    @staticmethod
    def response(city,entry,status):
        return {'city':city,'weather':entry[0],'updated_at':entry[1],'status':status,'source':'Open-Meteo'}

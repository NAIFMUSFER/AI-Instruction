"""Live retrieval from an explicit official-source catalogue; no invented rules."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from html.parser import HTMLParser
import re
import time
import urllib.request

CATALOG = (
 {'id':'sa-residential','url':'https://momah.gov.sa/ar/node/15715','title':'اشتراطات إنشاء المباني السكنية — وزارة البلديات والإسكان','kind':'official_reference','jurisdiction':'Saudi Arabia',
  'use':'مرجع الاشتراطات السكنية العام. يلزم التحقق من اشتراطات قطعة الأرض والمدينة قبل تطبيق أي رقم.'},
 {'id':'sa-architecture','url':'https://architsaudi.dasc.gov.sa/ar','title':'العمارة السعودية — الموجهات التصميمية','kind':'design_guidance','jurisdiction':'Saudi Arabia',
  'use':'تُراجع الموجهات بحسب موقع المشروع ونطاق تطبيقها. لا يُستنتج طراز ملزم من اسم المدينة وحده.'},
 {'id':'sa-urban-maps','url':'https://momah.gov.sa/en/node/15098','title':'الخرائط الحضرية — بلدي','kind':'official_reference','jurisdiction':'Saudi Arabia',
  'use':'مرجع للوصول إلى بيانات القطعة واستعمالاتها. لا يعني فتح صفحة الخدمة التحقق من أنظمة قطعة بعينها.'},
)
_MARKERS = {'sa-residential': 'اشتراطات إنشاء المباني السكنية',
            'sa-architecture': 'العمارة السعودية', 'sa-urban-maps': 'Urban Maps'}
_CACHE = {}
class Page(HTMLParser):
    def __init__(self):
        super().__init__(); self.skip=0; self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('script','style'): self.skip+=1
    def handle_endtag(self,tag):
        if tag in ('script','style'): self.skip=max(0,self.skip-1)
    def handle_data(self,data):
        if not self.skip:self.parts.append(data)

def _fetch(source):
    checked=datetime.now(timezone.utc).isoformat()
    try:
        # Redirects are disabled: user data never controls a destination.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs): return None
        opener=urllib.request.build_opener(NoRedirect)
        with opener.open(urllib.request.Request(source['url'],headers={'User-Agent':'ACS-reference-reader/1.0'}),timeout=8) as response:
            raw=response.read(1_000_001)
            if len(raw)>1_000_000: raise ValueError('too large')
        page=Page();page.feed(raw.decode('utf-8',errors='replace'))
        text=re.sub(r'\s+',' ',' '.join(page.parts)).strip()
        text=re.sub(r'[ـً-ٰٟ]', '', text)
        marker=_MARKERS[source['id']]
        if marker.casefold() not in text.casefold():raise ValueError('unverified document')
        return dict(source,status='retrieved',checked_at=checked,information_used=source['use'])
    except Exception:
        return dict(source,status='unavailable',checked_at=checked,information_used=None)

def research(city='',building_type='residential'):
    if not isinstance(city,str) or len(city)>120 or building_type not in {'residential','warehouse'}:raise ValueError('Invalid research context')
    key=building_type; cached=_CACHE.get(key)
    if cached and time.monotonic()-cached[0]<3600:sources=cached[1]
    else:
        with ThreadPoolExecutor(max_workers=2) as pool:
            sources=list(pool.map(_fetch,CATALOG if building_type=='residential' else CATALOG[1:]))
        _CACHE[key]=(time.monotonic(),sources)
    return {'ok':True,'city':city.strip(),'sources':sources,'search_scope':'official_source_catalogue',
      'local_rules_status':'NOT_VERIFIED','numeric_rules_applied':False,
      'message':'تم الوصول إلى بعض المراجع على الأقل. لم نقرأ منها أرقامًا ولم نطبّقها على تصميمك، واشتراطات المدينة وقطعة الأرض لم تتحقق.' if any(s['status']=='retrieved' for s in sources) else 'تعذّر جلب المراجع الآن. لم تُستخدم اشتراطات أو مراجع غير متحققة.'}

"""以 Firebase 使用者 ID Token 呼叫 Firestore；不使用管理員憑證。"""
import json, uuid, math
from urllib.request import Request, urlopen
from urllib.error import HTTPError
from urllib.parse import quote, urlencode
from datetime import datetime, timezone

def encode(v):
    if v is None: return {'nullValue': None}
    if isinstance(v,bool): return {'booleanValue':v}
    if isinstance(v,int): return {'integerValue':str(v)}
    if isinstance(v,float):
        if not math.isfinite(v): raise ValueError('數值無效')
        return {'doubleValue':v}
    if isinstance(v,str): return {'stringValue':v}
    if isinstance(v,list): return {'arrayValue':{'values':[encode(x) for x in v]}}
    if isinstance(v,dict): return {'mapValue':{'fields':{k:encode(x) for k,x in v.items()}}}
    raise ValueError('不支援的資料型別')

def decode(v):
    if 'nullValue' in v: return None
    if 'integerValue' in v: return int(v['integerValue'])
    if 'doubleValue' in v: return float(v['doubleValue'])
    if 'arrayValue' in v: return [decode(x) for x in v['arrayValue'].get('values',[])]
    if 'mapValue' in v: return {k:decode(x) for k,x in v['mapValue'].get('fields',{}).items()}
    for k in ('stringValue','booleanValue','timestampValue','referenceValue','geoPointValue','bytesValue'):
        if k in v: return v[k]
    raise ValueError('不支援的 Firestore 欄位')

class Firestore:
    def __init__(self,project,token):
        if not token: raise ValueError('請先登入 Google')
        self.token=token
        self.base='https://firestore.googleapis.com/v1/projects/'+quote(project,safe='')+'/databases/(default)/documents/places'
    def request(self,method,url,body=None):
        req=Request(url,data=json.dumps(body).encode() if body is not None else None,method=method,headers={'Authorization':'Bearer '+self.token,'Content-Type':'application/json'})
        try:
            with urlopen(req,timeout=20) as r: return json.loads(r.read() or b'{}')
        except HTTPError as e:
            raise RuntimeError(f'Firestore HTTP {e.code}：'+{401:'登入過期，請重新登入',403:'沒有權限，請確認家庭成員白名單',404:'資料不存在',409:'資料已變更',412:'資料已被其他成員更新，請重新整理再編輯'}.get(e.code,'請檢查網路及資料庫設定')) from None
    def all(self):
        out=[]; token=None
        while True:
            q={'pageSize':100}
            if token:q['pageToken']=token
            data=self.request('GET',self.base+'?'+urlencode(q))
            for d in data.get('documents',[]):
                p={k:decode(v) for k,v in d.get('fields',{}).items()};p.update(id=d['name'].rsplit('/',1)[-1],_version=d.get('updateTime'));out.append(p)
            token=data.get('nextPageToken')
            if not token:return out
    def save(self,p,identity):
        if not str(p.get('name','')).strip() or p.get('status') not in ('visited','wishlist','planning'): raise ValueError('名稱或狀態無效')
        lat,lng=float(p['lat']),float(p['lng'])
        if not (-90<=lat<=90 and -180<=lng<=180):raise ValueError('座標無效')
        fields={k:encode(p.get(k)) for k in ('name','status','visitedDate','rating','notes','videoUrl','photos','videos')};fields.update(lat=encode(lat),lng=encode(lng))
        for k in ('photos','videos'):
            for item in p.get(k,[]):
                if not str(item.get('url','')).startswith('https://'):raise ValueError('雲端模式不能儲存本機媒體網址')
        now={'timestampValue':datetime.now(timezone.utc).isoformat()};fields['updatedAt']=now
        if p.get('id'):
            if not p.get('_version'):raise ValueError('缺少資料版本，請重新整理')
            q=[('updateMask.fieldPaths',k) for k in fields]+[('currentDocument.updateTime',p['_version'])]
            return self.request('PATCH',self.base+'/'+quote(p['id'],safe='')+'?'+urlencode(q),{'fields':fields})
        fields.update(createdAt=now,createdBy=encode(identity['uid']),createdByEmail=encode(identity['email']))
        return self.request('POST',self.base+'?'+urlencode({'documentId':uuid.uuid4().hex}),{'fields':fields})
    def delete(self,p):
        if not p.get('_version'):raise ValueError('缺少資料版本，請重新整理')
        return self.request('DELETE',self.base+'/'+quote(p['id'],safe='')+'?'+urlencode({'currentDocument.updateTime':p['_version']}))

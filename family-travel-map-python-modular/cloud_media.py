"""透過既有 Pages 簽名 API 上傳 R2；不需 R2 私密金鑰。"""
import json, mimetypes
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from pathlib import Path
from media import MEDIA, MAX_VIDEO, MAX_PHOTO
SIGN_URL='https://family-travel-map.pages.dev/api/upload-url'

def upload(item,kind,token):
    if kind not in ('photo','video'): raise ValueError('媒體類型錯誤')
    name=item['path']; path=MEDIA/name
    if Path(name).name!=name or not path.is_file() or path.resolve().parent!=MEDIA.resolve(): raise ValueError('本機媒體不存在')
    if path.stat().st_size>(MAX_PHOTO if kind=='photo' else MAX_VIDEO): raise ValueError('媒體超過大小限制')
    ext=path.suffix.lower().lstrip('.')
    req=Request(SIGN_URL,data=json.dumps({'kind':kind,'ext':ext}).encode(),headers={'Authorization':'Bearer '+token,'Content-Type':'application/json'},method='POST')
    with urlopen(req,timeout=30) as r: result=json.load(r)
    target=urlsplit(result['uploadUrl']); public=urlsplit(result['publicUrl'])
    if target.scheme!='https' or not (target.hostname or '').endswith('.r2.cloudflarestorage.com') or public.scheme!='https': raise ValueError('上傳授權網址不合法')
    with path.open('rb') as f:
        req=Request(result['uploadUrl'],data=f,method='PUT',headers={'Content-Length':str(path.stat().st_size),'Content-Type':mimetypes.guess_type(path.name)[0] or 'application/octet-stream','Cache-Control':'public, max-age=31536000, immutable'})
        with urlopen(req,timeout=300) as r:
            if not 200<=r.status<300: raise RuntimeError('R2 上傳失敗')
    out={'url':result['publicUrl'],'path':result['path']}
    if kind=='video': out['name']=item.get('name','影片')
    return out

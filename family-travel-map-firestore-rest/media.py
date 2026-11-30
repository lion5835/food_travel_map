"""媒體僅寫入本機。匯入的雲端 URL 不會被刪除。"""
from pathlib import Path
from PIL import Image, ImageOps
import uuid, io
from database import ROOT
MEDIA=ROOT/'media'
MEDIA.mkdir(parents=True,exist_ok=True)
MAX_VIDEO=200*1024*1024
MAX_PHOTO=30*1024*1024

def photo(data):
    if len(data)>MAX_PHOTO: raise ValueError('照片超過 30 MB')
    name=uuid.uuid4().hex+'.webp'
    with Image.open(io.BytesIO(data)) as im:
        im=ImageOps.exif_transpose(im); im.thumbnail((1600,1600)); im.convert('RGB').save(MEDIA/name,'WEBP',quality=80)
    return {'url':'/local-media/'+name,'path':name}

def video(data, filename):
    if len(data)>MAX_VIDEO: raise ValueError('影片超過 200 MB')
    ext=Path(filename).suffix.lower()
    if ext not in ('.mp4','.mov','.webm','.m4v','.ogv'): raise ValueError('不支援的影片格式')
    name=uuid.uuid4().hex+ext
    (MEDIA/name).write_bytes(data)
    return {'url':'/local-media/'+name,'path':name,'name':Path(filename).name}

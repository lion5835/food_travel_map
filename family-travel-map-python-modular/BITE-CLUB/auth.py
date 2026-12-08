"""本機 OAuth：憑證只在 Python 伺服器記憶體，瀏覽器只持有隨機 session cookie。"""
import os, time, secrets, hashlib, base64, json
from urllib.parse import urlencode
from urllib.request import Request as HTTPRequest, urlopen
from urllib.error import HTTPError
from fastapi import Request
from starlette.responses import RedirectResponse, PlainTextResponse
from config import FIREBASE
from threading import RLock

ORIGIN='http://localhost:8788'
REDIRECT=ORIGIN+'/oauth/callback'
COOKIE='travel_oauth_session'
_pending={}; _sessions={}; _lock=RLock()

def post(url, data, form=False):
    body=urlencode(data).encode() if form else json.dumps(data).encode()
    try:
        with urlopen(HTTPRequest(url,data=body,headers={'Content-Type':'application/x-www-form-urlencoded' if form else 'application/json'}),timeout=20) as r:
            return json.load(r)
    except HTTPError as e:
        raise RuntimeError(f'登入服務 HTTP {e.code}，請檢查 OAuth 與 Firebase 設定') from None

def settings():
    cid=os.getenv('GOOGLE_OAUTH_CLIENT_ID',''); secret=os.getenv('GOOGLE_OAUTH_CLIENT_SECRET','')
    if not cid or not secret: raise RuntimeError('請先設定 GOOGLE_OAUTH_CLIENT_ID 和 GOOGLE_OAUTH_CLIENT_SECRET')
    return cid,secret

def exchange(code, verifier):
    cid,secret=settings()
    g=post('https://oauth2.googleapis.com/token',dict(code=code,client_id=cid,client_secret=secret,redirect_uri=REDIRECT,grant_type='authorization_code',code_verifier=verifier),True)
    f=post('https://identitytoolkit.googleapis.com/v1/accounts:signInWithIdp?'+urlencode({'key':FIREBASE['apiKey']}),dict(postBody=urlencode({'id_token':g['id_token'],'providerId':'google.com'}),requestUri=REDIRECT,returnSecureToken=True))
    if not f.get('emailVerified') or not f.get('email'): raise RuntimeError('Google email 未驗證')
    return dict(token=f['idToken'],refresh=f['refreshToken'],uid=f['localId'],email=f['email'],expires=time.time()+int(f['expiresIn']),deadline=time.time()+43200)

def identity(sid):
    with _lock:
        s=_sessions.get(sid)
        if not s or s['deadline']<time.time():
            _sessions.pop(sid,None); raise RuntimeError('請重新登入 Google')
        if s['expires']<time.time()+90:
            f=post('https://securetoken.googleapis.com/v1/token?'+urlencode({'key':FIREBASE['apiKey']}),{'grant_type':'refresh_token','refresh_token':s['refresh']},True)
            if f['user_id']!=s['uid']: raise RuntimeError('登入身分不一致')
            s.update(token=f['id_token'],refresh=f['refresh_token'],expires=time.time()+int(f['expires_in']))
        return {k:s[k] for k in ('token','uid','email')}

def consume_mode(sid):
    with _lock:
        session=_sessions.get(sid)
        return session.pop('mode',None) if session else None

def logout(sid):
    with _lock: _sessions.pop(sid,None)

def register(app):
    @app.get('/oauth/start/{mode}')
    def start(mode:str, request:Request):
        if mode not in ('cloud','import','food'): return PlainTextResponse('模式無效',400)
        if request.url.hostname!='localhost': return PlainTextResponse('請使用 http://localhost:8788',400)
        try: cid,_=settings()
        except RuntimeError as e: return PlainTextResponse(str(e),400)
        state=secrets.token_urlsafe(32); verifier=secrets.token_urlsafe(64); binding=secrets.token_urlsafe(32)
        challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip('=')
        with _lock:
            for k,v in list(_pending.items()):
                if v[3]<time.time(): _pending.pop(k,None)
            _pending[state]=(binding,verifier,mode,time.time()+600)
        r=RedirectResponse('https://accounts.google.com/o/oauth2/v2/auth?'+urlencode(dict(client_id=cid,redirect_uri=REDIRECT,response_type='code',scope='openid email profile',state=state,code_challenge=challenge,code_challenge_method='S256',prompt='select_account')))
        r.set_cookie('travel_oauth_state',binding,httponly=True,samesite='lax',max_age=600);return r
    @app.get('/oauth/callback')
    def callback(request:Request,state:str='',code:str=''):
        with _lock: p=_pending.pop(state,None)
        if not p or p[3]<time.time() or not secrets.compare_digest(p[0],request.cookies.get('travel_oauth_state','')) or not code:
            return PlainTextResponse('登入取消或驗證逾時，請返回首頁重試。',400)
        try: s=exchange(code,p[1])
        except Exception: return PlainTextResponse('Google / Firebase 登入交換失敗，請確認 OAuth client、回呼網址及 Firebase 設定。',400)
        sid=secrets.token_urlsafe(32)
        with _lock:
            _sessions.pop(request.cookies.get(COOKIE),None);s['mode']=p[2];_sessions[sid]=s
        target = '/food?google_login=1' if p[2] == 'food' else '/?login='+p[2]
        r=RedirectResponse(target);r.delete_cookie('travel_oauth_state');r.set_cookie(COOKIE,sid,httponly=True,samesite='lax',max_age=43200);r.headers['Cache-Control']='no-store';return r

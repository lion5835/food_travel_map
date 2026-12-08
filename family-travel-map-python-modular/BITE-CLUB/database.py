"""獨立 SQLite；不含任何 Firestore 寫入功能。"""
import sqlite3, json, uuid
from contextlib import contextmanager
from pathlib import Path
from datetime import datetime, timezone
ROOT = Path(__file__).resolve().parent / 'data'
class Store:
    def __init__(self, path=ROOT/'travel.sqlite3'):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as c:
            c.execute('CREATE TABLE IF NOT EXISTS places (id TEXT PRIMARY KEY, payload TEXT NOT NULL)')
    @contextmanager
    def connection(self):
        c=sqlite3.connect(self.path)
        try:
            with c: yield c
        finally: c.close()
    def all(self):
        with self.connection() as c:
            return [dict(json.loads(p), id=i) for i,p in c.execute('SELECT id,payload FROM places')]
    def save(self, p, ident=None):
        p = dict(p); p.pop('id',None)
        if not str(p.get('name','')).strip(): raise ValueError('請輸入名稱')
        if p.get('status') not in ('visited','wishlist','planning'): raise ValueError('狀態無效')
        lat,lng = float(p['lat']),float(p['lng'])
        if not (-90<=lat<=90 and -180<=lng<=180): raise ValueError('座標無效')
        p.update(lat=lat,lng=lng,updatedAt=datetime.now(timezone.utc).isoformat())
        ident = ident or uuid.uuid4().hex
        with self.connection() as c:
            c.execute('INSERT OR REPLACE INTO places VALUES (?,?)',(ident,json.dumps(p,ensure_ascii=False)))
        return ident
    def delete(self, ident):
        with self.connection() as c: c.execute('DELETE FROM places WHERE id=?',(ident,))
    def import_copies(self, rows):
        count=0
        existing={p.get('sourceId') for p in self.all()}
        for row in rows:
            source=str(row.get('id',''))
            if not source or source in existing: continue
            p=dict(row,sourceId=source)
            self.save(p); existing.add(source); count+=1
        return count

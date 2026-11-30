import unittest,tempfile,io
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from database import Store
import media
class Core(unittest.TestCase):
    def test_crud_and_import(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/'db.sqlite'); p={'name':'測試','lat':25,'lng':121,'status':'visited'}
            i=s.save(p);self.assertEqual(s.all()[0]['id'],i)
            s.save(dict(p,name='新名稱'),i);self.assertEqual(s.all()[0]['name'],'新名稱')
            with self.assertRaises(ValueError):s.save(dict(p,lat=100))
            self.assertEqual(s.import_copies([dict(p,id='source')]),1)
            self.assertEqual(s.import_copies([dict(p,id='source')]),0)
            s.delete(i);self.assertEqual(len(s.all()),1)
    def test_media(self):
        with tempfile.TemporaryDirectory() as d,patch.object(media,'MEDIA',Path(d)):
            b=io.BytesIO();Image.new('RGB',(2000,1000)).save(b,'PNG'); p=media.photo(b.getvalue())
            with Image.open(Path(d)/p['path']) as im:self.assertEqual(im.size,(1600,800));self.assertEqual(im.format,'WEBP')
            v=media.video(b'test','sample.mp4');self.assertEqual((Path(d)/v['path']).read_bytes(),b'test')
            with self.assertRaises(ValueError):media.video(b'x','bad.exe')
if __name__=='__main__':unittest.main()

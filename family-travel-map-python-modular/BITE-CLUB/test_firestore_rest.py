import unittest
from unittest.mock import patch
from firestore_rest import Firestore,encode,decode
from urllib.parse import urlparse,parse_qs
class RestTests(unittest.TestCase):
    def setUp(self):
        self.api=Firestore('test-only','fake-token');self.p=dict(name='測試',status='visited',lat=25,lng=121,photos=[],videos=[])
    def test_types(self):
        v={'n':None,'b':True,'i':3,'x':1.5,'a':['你好',{'url':'https://example.com'}]};self.assertEqual(decode(encode(v)),v)
    def test_pages(self):
        d={'name':'places/a','fields':{'name':encode('測試')},'updateTime':'v1'}
        with patch.object(self.api,'request',side_effect=[{'documents':[d],'nextPageToken':'next'},{'documents':[]}]) as m:
            self.assertEqual(self.api.all()[0]['_version'],'v1');self.assertIn('pageToken=next',m.call_args.args[1])
    def test_create_patch_delete(self):
        with patch.object(self.api,'request',return_value={}) as m:
            self.api.save(self.p,{'uid':'u','email':'e'});method,url,body=m.call_args.args;self.assertEqual(method,'POST');self.assertEqual(body['fields']['createdBy']['stringValue'],'u')
            p=dict(self.p,id='a',_version='v1');self.api.save(p,{});method,url,body=m.call_args.args;self.assertEqual(method,'PATCH');self.assertNotIn('createdBy',body['fields']);self.assertEqual(parse_qs(urlparse(url).query)['currentDocument.updateTime'],['v1'])
            self.api.delete(p);self.assertEqual(m.call_args.args[0],'DELETE');self.assertIn('currentDocument.updateTime=v1',m.call_args.args[1])
    def test_safety(self):
        with patch.object(self.api,'request') as m:
            with self.assertRaises(ValueError):self.api.save(dict(self.p,photos=[{'url':'/local-media/x'}]),{})
            with self.assertRaises(ValueError):self.api.delete({'id':'a'})
            m.assert_not_called()
if __name__=='__main__':unittest.main()

import unittest, tempfile, json, time
from pathlib import Path
from unittest.mock import patch, MagicMock
import auth, cloud_media

class Integrations(unittest.TestCase):
    def test_exchange(self):
        with patch.object(auth,'settings',return_value=('client','secret')),patch.object(auth,'post',side_effect=[{'id_token':'google-token'},{'emailVerified':True,'email':'test@example.com','idToken':'firebase-token','refreshToken':'refresh','localId':'uid','expiresIn':'3600'}]) as call:
            result=auth.exchange('code','verifier')
            self.assertEqual(result['token'],'firebase-token')
            self.assertIn('id_token=google-token',call.call_args.args[1]['postBody'])
            self.assertEqual(call.call_args_list[0].args[1]['code_verifier'],'verifier')
    def test_one_time_mode_and_logout(self):
        auth._sessions['test']={'mode':'cloud','deadline':time.time()+60}
        self.assertEqual(auth.consume_mode('test'),'cloud'); self.assertIsNone(auth.consume_mode('test'))
        auth.logout('test');self.assertNotIn('test',auth._sessions)
    def test_refresh(self):
        auth._sessions['test']=dict(token='old',refresh='r',uid='u',email='e',expires=0,deadline=time.time()+60)
        try:
            with patch.object(auth,'post',return_value={'user_id':'u','id_token':'new','refresh_token':'r2','expires_in':'3600'}):
                self.assertEqual(auth.identity('test')['token'],'new')
        finally:auth.logout('test')
    def test_r2(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'a.webp').write_bytes(b'test')
            sign=MagicMock();sign.__enter__.return_value.read.return_value=json.dumps({'uploadUrl':'https://test.r2.cloudflarestorage.com/bucket/a?sig=fake','publicUrl':'https://media.example.com/a','path':'photos/a'}).encode()
            put=MagicMock();put.__enter__.return_value.status=200
            with patch.object(cloud_media,'MEDIA',p),patch.object(cloud_media,'SIGN_URL','https://example.com/api/upload-url'),patch.object(cloud_media,'urlopen',side_effect=[sign,put]) as call:
                self.assertEqual(cloud_media.upload({'path':'a.webp'},'photo','token')['path'],'photos/a')
                self.assertEqual(call.call_args.args[0].get_method(),'PUT')
                with self.assertRaises(ValueError):cloud_media.upload({'path':'../a.webp'},'photo','token')

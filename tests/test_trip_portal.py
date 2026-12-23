"""Offline Ctrip desktop fixtures. No live links or images are requested."""
import http.client
import io
import unittest
from unittest.mock import Mock,patch

import trip_portal as p

TITLE='上海 ·  2026上海动漫文化博览会（CP33）'
DATE='2026.12.26-2026.12.27'
ADDRESS='上海市青浦区徐泾镇崧泽大道333号'
PROMPT='扫码前往微信小程序，查看相关商品，开启便捷之旅！'
SRC='https://dimg04.c-ctrip.com/images/ExampleImage123.jpg'
IMAGE=f'<img class="qrcordImg" src="{SRC}" alt=""/>'
INFO=f'''<div class="baseInfoModule"><div class="baseInfoMain">
<div class="titleView"><div class="title"><h1>{TITLE}</h1></div></div>
<div class="baseInfoContent">
  <div class="baseInfoItem"><p class="baseInfoTitle">地址</p><p class="baseInfoText">{ADDRESS}</p></div>
  <div class="baseInfoItem"><p class="baseInfoTitle">开放时间</p>
    <p class="baseInfoText cursor openTimeText">{DATE}</p></div>
</div></div></div>'''
QR=f'''<div class="qrcord">
<div class="qrcordTitle"><span class="qrcordText">{PROMPT}</span></div>
<div class="imgListView"><div class="imgView">{IMAGE}<span class="imgTitle">微信小程序</span></div></div>
</div>'''
TICKET=f'<div class="ticketModule ticketModuleRef">{QR}</div>'
ITEM=f'<div class="moduleWrap"><div class="mainModule">{TICKET}</div></div>'
PAGE=f'<div class="poiDetailPage">{INFO}{ITEM}</div>'


class TripPortal(unittest.TestCase):
    def setUp(self):
        self.https=self.enterContext(patch.object(p.http.client,'HTTPSConnection'))
        self.conn=self.https.return_value
        self.headers={'Content-Type':'text/html; charset=utf-8'}
        self.resp=Mock(status=200,getheader=self.headers.get)
        self.conn.getresponse.return_value=self.resp

    def read(self,html):
        self.stream=io.BytesIO(html.encode('utf-8'))
        self.resp.read=self.stream.read
        return p.read()

    def test_anonymous_fixed_site_no_image_fetch_or_inventory(self):
        self.assertEqual(self.read(PAGE+'<div>12月26日普通票108元立即购买</div>'),{'verified':True})
        self.https.assert_called_once_with('you.ctrip.com',timeout=5)
        self.conn.request.assert_called_once()
        req=self.conn.request.call_args
        self.assertEqual(req.args,('GET','/sight/shanghai2/159309042.html?poiType=66&scene=online'))
        self.assertEqual('https://you.ctrip.com'+req.args[1],p.URL)
        self.assertEqual(set(map(str.lower,req.kwargs['headers'])),{'accept','accept-encoding','user-agent'})
        self.conn.close.assert_called_once()

    def test_wrong_event_missing_date_address_or_wechat_label(self):
        for field in (TITLE,ADDRESS,DATE,PROMPT,'微信小程序','开放时间'):
            with self.subTest(field=field):
                self.assertEqual(self.read(PAGE.replace(field,'其他活动')),{'verified':False})
        for wrong in ('上海 · 大世界动漫PASS卡',TITLE+'VIP',TITLE.replace('33','34')):
            with self.subTest(title=wrong):
                self.assertEqual(self.read(PAGE.replace(TITLE,wrong)),{'verified':False})

    def test_no_cross_item_or_hidden_fallback(self):
        for fake in ('<script>'+QR+'</script>','<div class="recommend">'+QR+'</div>',
                     '<aside>'+QR+'</aside>','<div hidden>'+QR+'</div>',
                     '<div aria-hidden="true">'+QR+'</div>',QR.replace('imgView','imgView" style="opacity:0'),
                     QR.replace(IMAGE,IMAGE.replace('<img','<img style="display: none;"')),
                     QR.replace(IMAGE,''),QR+QR):
            with self.subTest(fake=fake[:45]):
                self.assertEqual(self.read(PAGE.replace(QR,fake)),{'verified':False})
        for fake in (PAGE.replace(QR,'')+PAGE,PAGE.replace(INFO,'')+PAGE,
                     '<div class="recommend">'+PAGE+'</div>',PAGE.replace(INFO,INFO+INFO),
                     PAGE.replace(TICKET,'')+ITEM,PAGE[:PAGE.index(QR)+len(QR)]):
            self.assertEqual(self.read(fake),{'verified':False})

    def test_unsupported_or_ambiguous_qr_image(self):
        for src in ('','javascript:void(0)','http://dimg04.c-ctrip.com/images/mockimage.png',
                    SRC+'.example.org',SRC.replace('com/','com.example.org/'),SRC+'?redirect=x',
                    SRC.replace('/images/','/avatars/')):
            with self.subTest(src=src):
                self.assertEqual(self.read(PAGE.replace(SRC,src)),{'verified':False})
        self.assertEqual(self.read(PAGE.replace(IMAGE,IMAGE+IMAGE)),{'verified':False})
        self.assertEqual(self.read(PAGE.replace('qrcordImg','logo')),{'verified':False})

    def test_bounded_prefix_split_utf8_and_early_completion(self):
        split=p._CHUNK-len(PAGE.split(TITLE)[0].encode('utf-8'))-1
        html=' '*split+PAGE+'x'*p._LIMIT
        self.headers['Content-Length']=str(len(html.encode('utf-8')))
        self.assertEqual(self.read(html),{'verified':True})
        self.assertEqual(self.stream.tell(),2*p._CHUNK)
        self.assertEqual(self.read(' '*p._LIMIT+PAGE),{'verified':False})
        self.assertEqual(self.stream.tell(),p._LIMIT)
        self.assertEqual(self.read(PAGE[:PAGE.index(IMAGE)]),{'verified':False})

    def test_no_redirect_retry_or_unsupported_content(self):
        self.headers['Location']='https://example.org'
        for status in (301,302,403,412,429,503):
            self.resp.status=status
            self.conn.request.reset_mock()
            with self.subTest(status=status),self.assertRaises(OSError):self.read(PAGE)
            self.conn.request.assert_called_once()
            self.assertEqual(self.stream.tell(),0)
        self.resp.status=200
        for key,value in [('Content-Type','application/json'),('Content-Encoding','gzip')]:
            with self.subTest(key=key),patch.dict(self.headers,{key:value}),self.assertRaises(ValueError):
                self.read(PAGE)
        for exc in (http.client.IncompleteRead(b''),TimeoutError()):
            self.conn.getresponse.side_effect=exc
            with self.subTest(exc=exc),self.assertRaises(OSError):self.read(PAGE)


if __name__=='__main__':unittest.main()

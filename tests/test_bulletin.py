"""Local fixtures only. All HTTP calls in these tests use mock connections."""
import http.client
import io
import unittest
from unittest.mock import Mock,patch

import bulletin as b

INTRO='<a>#CP33#</a> COMICUP33 SHANGHAI 【第二波门票预约】⏰ #12月23日18:00# 开启！'
VENUE='2026上海动漫文化博览会 12月26日-27日 | 国家会展中心（上海）'
LINKS="""【CPP手机端预约购票】www.allcpp.cn/allcpp/event/event.do?event=7454
【小芒票务预约】d.tazai.com/zK-Qc
【携程门票预约】t.ctrip.cn/jMy91EH
【奇谷米门票预约】web.qigumi.com/share/goodsDetails?goods_id=300083295
【会员购门票预约】show.bilibili.com/platform/detail.html?id=1008877
【进入支付宝CP33活动页预约购票】u.alipay.cn/_4TV9CJjVCeLnJexBA428XM"""
TEXT=INTRO+'<br>特典领取 10:00-16:30<br>'+LINKS+'<br>'+VENUE

def post(text=TEXT):
    return ('<main><div class="styles__abc__card styles__abc__cardSingle">'
            '<div class="styles__abc__header"><span class="styles__abc__name">COMICUP囧猫娘</span>'
            '<span>VIP</span></div><div class="styles__abc__htmlText">'+text+'</div></div></main>')

class Bulletin(unittest.TestCase):
    def test_expected(self):
        self.assertEqual(b._parse(post()),{'verified':True})
        self.assertEqual(b._parse(post().replace('18:00','18：<span>00</span>')),{'verified':True})

    def test_sibling_and_injected_content_ignored(self):
        for tag in ['<script>12月24日19:00</script>','<!-- 12月24日19:00 -->',
                    '<div class="styles__x__comments">12月24日19:00</div>',
                    '<div class="styles__x__recommend">12月24日19:00</div>',
                    '<span hidden>12月24日19:00</span>']:
            with self.subTest(tag=tag):
                self.assertEqual(b._parse(post(TEXT+tag)+tag),{'verified':True})
        self.assertEqual(b._parse(post()+'<div class="styles__a__recommend">'+post()+'</div>'),{'verified':True})

    def test_incomplete_or_unidentified(self):
        for html in [post()+post(),post().replace('囧猫娘','其他'),post().replace('第二波','第一波'),
                     post().replace('2026上海','2025上海'),post().replace('国家会展中心','其他场馆'),
                     post().replace('#12月23日18:00#',''),post(TEXT+'请完成验证'),'<script>'+post()+'</script>',
                     '<div class="styles__a__recommend">'+post()+'</div>',post().split('</div></div></main>')[0]]:
            with self.subTest(html=html[:60]),self.assertRaises(ValueError):
                b._parse(html)

    def test_announcement_changed(self):
        for text in [TEXT.replace('18:00','19:00'),TEXT.replace('23日','24日'),
                     TEXT+'更正为12月23日19:00',TEXT+'改期',TEXT.replace('携程','其他'),
                     TEXT.replace('300083295','3000832950'),TEXT.replace('jMy91EH','jMy91EK'),
                     TEXT.replace(LINKS,''),TEXT+'【其他门票预约】example.org/new']:
            with self.subTest(text=text[:90]):
                self.assertEqual(b._parse(post(text)),{'verified':False})

    def test_no_filling_missing_link_from_comment(self):
        page=post(TEXT.replace('t.ctrip.cn/jMy91EH',''))+'<aside>'+LINKS+'</aside>'
        self.assertEqual(b._parse(page),{'verified':False})

    def setUp(self):
        self.https=self.enterContext(patch.object(b.http.client,'HTTPSConnection'))
        self.conn=self.https.return_value
        self.data=post().encode('utf8')
        self.headers={'Content-Type':'text/html; charset=utf-8','Content-Length':str(len(self.data))}
        self.resp=Mock(status=200,getheader=self.headers.get,read=io.BytesIO(self.data).read)
        self.conn.getresponse.return_value=self.resp

    def test_anonymous_fixed_endpoint(self):
        self.assertEqual(b.read(),{'verified':True})
        self.https.assert_called_once_with('weibo.com',timeout=5)
        self.conn.request.assert_called_once()
        call=self.conn.request.call_args
        method,path=call.args
        self.assertEqual(method,'GET')
        self.assertEqual('https://weibo.com'+path,b.URL)
        self.assertEqual(b.URL,'https://weibo.com/2/detail/5378951611680550')
        self.assertEqual(set(map(str.lower,call.kwargs['headers'])),{'accept','accept-encoding','user-agent'})
        self.conn.close.assert_called_once()

    def test_no_redirect_or_retries(self):
        self.headers['Location']='https://example.org/'
        for code in (301,302,307,401,403,429,503):
            self.resp.status=code
            self.conn.request.reset_mock()
            with self.subTest(status=code),self.assertRaises(OSError):b.read()
            self.conn.request.assert_called_once()

    def test_content_rejected(self):
        for key,value in [('Content-Type','application/json'),('Content-Encoding','gzip'),
                          ('Content-Length',str(b._LIMIT+1)),('Content-Length','wrong')]:
            with self.subTest(key=key),patch.dict(self.headers,{key:value}),self.assertRaises(ValueError):
                b.read()

    def test_size_and_truncation(self):
        self.headers['Content-Length']=str(len(self.data)+1)
        with self.assertRaises(ValueError):b.read()
        del self.headers['Content-Length']
        self.resp.read=Mock(return_value=b'x'*(b._LIMIT+1))
        with self.assertRaises(ValueError):b.read()
        self.resp.read.assert_called_once_with(b._LIMIT+1)

    def test_bad_transport(self):
        for exc in (http.client.IncompleteRead(b''),TimeoutError()):
            self.conn.getresponse.side_effect=exc
            with self.subTest(error=type(exc)),self.assertRaises(OSError):b.read()

if __name__=='__main__':unittest.main()

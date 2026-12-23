"""Synthetic organizer posts. HTTPS requests, stream reads and the clock are local doubles."""
import http.client
import unittest
from unittest.mock import Mock,patch
from datetime import datetime
import organizer_feed as feed

NOW=datetime(2026,12,23,18,50,tzinfo=feed.TZ)
BADGE='<i class="blue-v"></i>'
PROFILE=f'<div class="profile"><b class="name">COMICUP囧猫娘</b>{BADGE}<span class="tags">COMICUP官方微博</span></div>'
ID='5379351592046077'
BODY=('#CP33#第二波门票均已锁定，CPP平台已锁定的订单30分钟内未付款会逐渐回流，'
      '大家可以等待18:33左右的回流；其他平台的未付款订单会自主回流。')

def post(text=BODY,when='2026-12-23 18:03',ident=ID,author='COMICUP囧猫娘',badge=BADGE):
    return (f'<a class="post-link" href="/news/detail/{ident}.html"><article class="post">'
            f'<div class="post-head"><span class="uname">{author}</span>{badge}<span class="time">{when}</span></div>'
            f'<div class="post-text">{text}</div></article></a>')


class OrganizerFeed(unittest.TestCase):
    def setUp(self):
        self.https=self.enterContext(patch.object(http.client,'HTTPSConnection'))
        self.conn=self.https.return_value
        self.headers={'Content-Type':'text/html; charset=utf-8'}
        self.response=Mock(status=200,getheader=self.headers.get)
        self.response.read.return_value=(PROFILE+post()).encode('utf8')
        self.conn.getresponse.return_value=self.response

    def parse(self,posts):
        return feed._parse(PROFILE+posts,NOW)

    def reject(self,html):
        with self.assertRaises(ValueError):feed._parse(html,NOW)

    def test_old_pin_and_position_do_not_decide_recency(self):
        older=post('COMICUP33 门票售罄','2026-12-23 18:03','7777777777777777')
        latest=post('COMICUP 33 退票说明','2026-12-23 18:21来自 网页版','1111111111111111')
        pinned=post('#CP33# 第一波门票预约','2026-12-17 19:00').replace('class="post"','class="post pinned"')
        unrelated=post('#CP33# 作者见面会','2026-12-23 18:50')
        for items in (pinned+latest+older+unrelated,unrelated+pinned+older+latest):
            self.assertEqual(self.parse(items),dict(published='12-23 18:21',ident='1111111111111111',
                                                      summary='主办方更新了退票说明，请查看原文'))

    def test_second_wave_boundary_and_china_clock(self):
        for when in ('18:00','18:50'):
            with self.subTest(when=when):
                self.assertEqual(self.parse(post(when='2026-12-23 '+when))['published'],'12-23 '+when)
        for when in ('2026-12-23 17:59','2026-12-17 19:00','2026-12-23 18:51','2026-12-24 00:00',
                     '2026-12-32 18:19','2026-12-23 18:61','2026-12-23 24:00','2026-12-23 18:011',
                     '2025-12-23 18:10','2026-11-23 18:14','2026-12-23','刚刚',''):
            with self.subTest(when=when):self.reject(PROFILE+post(when=when))

    def test_unrelated_titles_and_non_ticket_topics(self):
        for text in ('CP32 门票回流','CP330 余票','COMICUP 333 售罄','XCP33 开票','CP33A 门票预约',
                     '#CP33# 第一波门票预约','CP33 第一波回流说明','CP33 纪念票根领取说明','门票售完','其他展会放票',''):
            with self.subTest(text=text):self.reject(PROFILE+post(text))

    def test_identity_requires_verified_profile_and_matching_signed_post(self):
        for profile in ('',PROFILE+PROFILE,PROFILE.replace(BADGE,''),PROFILE.replace('COMICUP囧猫娘','同名票务'),
                        PROFILE.replace('COMICUP官方微博','其他账号'),PROFILE.replace('COMICUP官方微博','非COMICUP官方微博'),
                        PROFILE.replace('class="name"','hidden class="name"')):
            with self.subTest(profile=profile):self.reject(profile+post())
        for row in (post(author='其他账号'),post(author=''),post(badge=''),post(badge='<i class="blue-v" hidden></i>'),
                    post().replace('class="uname"','class="uname time"'),
                    post().replace('</article>','<div class="post-text">第二条正文</div></article>'),
                    post().replace('</a>','')):
            with self.subTest(row=row):self.reject(PROFILE+row)

    def test_never_join_identity_or_body_across_separate_blocks(self):
        split_profile=PROFILE.replace(BADGE,'')+'<div class="profile">'+BADGE+'</div>'
        split_article=post().replace('<div class="post-text">','</article><article class="post"><div class="post-text">')
        split_head=post().replace(BADGE,'</div><div class="post-head">'+BADGE)
        for block,html in (('profile',split_profile+post()),('article',PROFILE+split_article),('head',PROFILE+split_head)):
            with self.subTest(block=block):self.reject(html)

    def test_repost_cannot_supply_body_or_complete_a_partial_summary(self):
        for role in ('post-repost','quoted','comment','recommend','post-actions'):
            block=f'<section class="{role}"><div class="post-text">{BODY}</div></section>'
            with self.subTest(role=role):
                self.reject(PROFILE+post('转发微博'+block))
                self.reject(PROFILE+post('#CP33#'+block))
                self.reject(PROFILE+post('#CP33#').replace('</article>',block+'</article>'))
                self.reject(PROFILE+f'<div class="{role}">'+post()+'</div>')
                self.assertEqual(self.parse(post('#CP33# 退票说明'+block))['summary'],'主办方更新了退票说明，请查看原文')

    def test_hidden_or_non_text_contents_cannot_add_news(self):
        for attr in ('hidden','aria-hidden="true"','style="display: none;"','style="visibility: hidden"',
                     'style="opacity:0"','style="opacity: 0.0 !important;"'):
            with self.subTest(attr=attr):
                self.reject(PROFILE+f'<div {attr}>'+post()+'</div>')
                self.reject(PROFILE+post(f'#CP33#<span {attr}>门票售罄</span>'))
        for tag in ('script','style','aside','template','noscript','iframe','nav','footer','svg'):
            with self.subTest(tag=tag):self.reject(PROFILE+post(f'#CP33#<'+tag+'>开票</'+tag+'>'))

    def test_precise_return_time_requires_the_verified_id_and_complete_text(self):
        expected=dict(published='12-23 18:03',ident=ID,summary='CPP 未付款订单约从 18:33 起陆续回流，其他平台自行回流')
        for text in (BODY,BODY.replace('CPP','\nCPP ').replace('18:33','<b>18:33</b>')):
            self.assertEqual(self.parse(post(text)),expected)
        for row in (post(ident='1111111111111111'),post(BODY+' 已更正'),post(BODY.replace('18:33','18:43')),
                    post(BODY.replace('左右的回流','左右的回流已经取消')),post(BODY[:-1])):
            with self.subTest(row=row):
                self.assertEqual(self.parse(row)['summary'],'主办方更新了回流说明，请查看原文')

    def test_news_is_not_inventory_and_never_echoes_untrusted_text(self):
        extra=' 12月26日普通票 108 元 有余票 <span>https://example.invalid/secret</span>'
        self.assertEqual(self.parse(post(BODY+extra)),
                         dict(published='12-23 18:03',ident=ID,summary='主办方更新了回流说明，请查看原文'))
        for message,summary in (('退票说明','主办方更新了退票说明，请查看原文'),
                                ('门票售罄','售票情况有新说明，请查看原文'),
                                ('回流','主办方更新了回流说明，请查看原文'),
                                ('加售','票务动态有更新，请查看原文')):
            self.assertEqual(self.parse(post('CP33 '+message+extra)),dict(published='12-23 18:03',ident=ID,summary=summary))

    def test_malformed_links_and_ids_rejected(self):
        path='/news/detail/'+ID+'.html'
        self.assertEqual(feed.link(ID),'https://www.sina.cn'+path)
        for ident in ('',ID[:-1],ID+'0','-'+ID[1:],'１'*16,'../'+ID,ID+'?q=x',ID+'\n',int(ID),None):
            with self.subTest(ident=ident),self.assertRaises(ValueError):feed.link(ident)
        for value in (path+'#more',path+'?id='+ID,'https://example.invalid'+path,'//example.invalid'+path,
                      path.replace('detail','other'),path.replace(ID,ID[:-1]),path.replace(ID,ID+'9')):
            with self.subTest(path=value):self.reject(PROFILE+post().replace(path,value))

    def test_fixed_anonymous_request_does_not_fetch_post_links(self):
        with patch.object(feed,'datetime',wraps=datetime) as clock:
            clock.now.return_value=NOW
            self.assertEqual(feed.read()['ident'],ID)
            clock.now.assert_called_once_with(feed.TZ)
        self.assertEqual(feed.URL,'https://www.sina.cn/media/1843256734')
        self.https.assert_called_once_with('www.sina.cn',timeout=5)
        self.conn.request.assert_called_once()
        req=self.conn.request.call_args
        self.assertEqual(req.args,('GET','/media/1843256734'))
        self.assertEqual(set(map(str.lower,req.kwargs['headers'])),{'accept','accept-encoding','user-agent'})
        self.response.read.assert_called_once_with(512*1024+1)
        self.conn.close.assert_called_once()

    def test_refusal_and_redirect_never_retried(self):
        self.headers['Location']='https://example.invalid/'
        for status in (301,302,307,401,403,429,503):
            with self.subTest(status=status):
                self.https.reset_mock()
                self.response.status=status
                with self.assertRaises(OSError):feed.read()
                self.https.assert_called_once_with('www.sina.cn',timeout=5)
                self.conn.request.assert_called_once()
                self.response.read.assert_not_called()
                self.conn.close.assert_called_once()

    def test_reject_invalid_response_and_oversized_body(self):
        for key,value in (('Content-Length',str(512*1024+1)),('Content-Type','application/json'),
                          ('Content-Encoding','gzip'),('Content-Length','-1')):
            with self.subTest(key=key),patch.dict(self.headers,{key:value}),self.assertRaises(ValueError):feed.read()
        self.response.read.assert_not_called()
        self.response.read.return_value=b'x'*(512*1024+1)
        with self.assertRaises(ValueError):feed.read()
        self.response.read.assert_called_once_with(512*1024+1)


if __name__=='__main__':unittest.main()

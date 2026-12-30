from unittest import TestCase
from jet_sample import process,games,COL
from sky_import import parse
class JetTest(TestCase):
    def test_alias(self):
        self.assertEqual(games('#NARAKA: BLADEPOINT'),['1203220'])
        self.assertEqual(games('Marvel_Rivals'),['2767030'])
        self.assertEqual(games('Naraka unrelated'),[])
    def test_updates(self):
        posts={}
        def send(text,op='create'):
            process(dict(kind='commit',did='did:plc:example',commit=dict(operation=op,collection=COL,
              rkey='abc',record=dict(text=text,createdAt='2026-12-25T16:00:00Z'))),posts)
        send('Marvel Rivals crashing')
        send('Marvel Rivals lag','update')
        self.assertEqual(len(posts),1)
        self.assertEqual(parse(dict(posts=list(posts.values())),'2767030')[0][0][4],'Marvel Rivals lag')
        send('other','update')
        self.assertFalse(posts)
        send('永劫无间 twitch.tv/test')
        self.assertFalse(posts)
        send('永劫无间')
        send('','delete')
        self.assertFalse(posts)

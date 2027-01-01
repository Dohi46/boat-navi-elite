import unittest
from night_official import verify

doc = dict(date='2027-01-01', races=[dict(venue=9, race=1, result=None)])
text = 'STARTK\n09KBGN\n2027/01/01\n' + ''.join(
    f' {n}R 中止\n' for n in range(1, 13)) + '09KEND\nFINALK'


class Bulletin(unittest.TestCase):
    def test_explicit_only(self):
        self.assertEqual(verify(doc, text), ['9:1'])
        for bad in (text[:-2], text.replace('01/01', '01/02'), text.replace(' 2R', ' 1R'),
                    text.replace('中止', '不成立'), text.replace('中止', '未確定'),
                    text.replace('09KEND', ' 1R abc H1800m\n09KEND')):
            with self.assertRaises(ValueError):
                verify(doc, bad)

    def test_conflicting_result(self):
        with self.assertRaises(ValueError):
            verify(dict(doc, races=[dict(venue=9, race=1, result={'stake':500})]), text)


if __name__ == '__main__':
    unittest.main()

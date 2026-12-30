import unittest

from cell_signaling.semantic_rules import REQUIRED, SUPPORTING, validate
from cell_signaling.test_requirements import CASES


class SemanticRules(unittest.TestCase):
    def check(self, code, **overrides):
        params = CASES[code]
        context = dict(required=list(REQUIRED[code]), supporting=[], links=[], actor='Operations',
                       quote='Operations must notify security within one day of incident.',
                       params=params)
        context.update(overrides)
        return validate(code, **context)

    def test_all_patterns(self):
        self.assertEqual(set(CASES), set(REQUIRED))
        self.assertEqual(set(REQUIRED), set(SUPPORTING))
        for code in CASES:
            with self.subTest(pattern=code):
                self.assertFalse(self.check(code, supporting=list(SUPPORTING[code])))
                self.assertTrue(self.check(code, required=[]))
                self.assertTrue(self.check(code, supporting=list(REQUIRED[code])))
                self.assertTrue(self.check(code, required=list(SUPPORTING[code])))

    def test_cross_contamination(self):
        self.assertTrue(self.check('P03', required=['assignment_record','completion_log']))
        self.assertTrue(self.check('P01', supporting=['review_schedule']))
        self.assertTrue(self.check('P03', supporting=['assignment_record']))

    def test_actor(self):
        self.assertTrue(self.check('P15', actor=None))
        self.assertTrue(self.check('P15', actor='security'))
        self.assertTrue(self.check('P15', actor='Tech'))

    def test_temporal_links(self):
        quote = 'Operations must approve before notification'
        link = dict(type='prerequisite', target='notification', quote=quote)
        self.assertTrue(self.check('P05', links=[link], quote=quote))
        quote = 'Operations must deploy after test'
        link.update(target='test', quote=quote)
        self.assertFalse(self.check('P12', links=[link], quote=quote))
        quote = 'Operations must deploy before test'
        link.update(quote=quote)
        self.assertTrue(self.check('P12', links=[link], quote=quote))

    def test_trigger(self):
        link = dict(type='trigger', target='incident', quote='one day of incident')
        self.assertFalse(self.check('P15', links=[link]))
        self.assertTrue(self.check('P15', links=[link, link]))
        self.assertTrue(self.check('P15', links=[dict(link, quote='after incident')]))

    def test_wrong_types(self):
        for key in ('required','supporting','links','actor','params','quote'):
            self.assertTrue(self.check('P01', **{key:[{}]}))

import os, sys, unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'app'))
import levels


class DocumentHintTests(unittest.TestCase):
    def test_text_asks_once_and_saves_only_after_yes(self):
        t = levels.DOCUMENT_TEXT
        for part in ('/contracts/propose', '/contracts/confirm', 'ONE question', 'Only after a clear yes',
                     'never ask extra questions', 'outside service'):
            self.assertIn(part, t)
        self.assertLess(t.index('/contracts/propose'), t.index('/contracts/confirm'))

    def test_only_fields_money_knows(self):
        import re
        fields = re.search(r'fields for: (.*?)\. Leave', levels.DOCUMENT_TEXT).group(1)
        for f in ('name', 'kind', 'start', 'end', 'monthly_payment', 'miles_per_year'):
            self.assertIn(f, fields)


if __name__ == '__main__':
    unittest.main()

"""Offline regression tests for the joint site/feed publication view."""
import unittest
from copy import deepcopy
from datetime import datetime
from unittest.mock import patch

from publishing.validate_public_batch import ValidationError, publication_view, validate_payload


class TestSelection(unittest.TestCase):
    day = '20270101'

    def setUp(self):
        self.item = dict(public_id='gai-20270101-001', title='Example', excerpt='Summary',
                         content_html='Article', source_name='Test', source_url='https://example.org/news',
                         source_published_date=None, event_action='none')
        self.second = dict(self.item, public_id='gai-20270101-002')
        self.batch = dict(schema_version='1.0', batch_id=self.day + '-0715',
                          generated_at_bjt='2027-01-01T07:10:00+08:00',
                          target_publish_at_bjt='2027-01-01T07:10:00+08:00')

    def choose(self, *items):
        result = publication_view(dict(self.batch, items=list(items)), self.day)
        validate_payload(result)
        return result['items']

    def test_mixed_keeps_identity_and_source(self):
        for field, value in [('source_url','http://example.org'), ('source_url','https://'),
                              ('title',''), ('source_name',None), ('content_html',' ')]:
            bad = dict(self.item, **{field: value})
            before = deepcopy(bad)
            self.assertEqual(self.choose(bad, self.second), [self.second])
            self.assertEqual(bad, before)

    def test_optional_tags(self):
        for labels in [None, [], {'stage':'bad'}]:
            self.assertEqual(self.choose(dict(self.item, news_labels=labels)), [self.item])

    def test_zero_is_distinct_from_all_rejected(self):
        self.assertEqual(self.choose(), [])
        with self.assertRaises(ValidationError):
            self.choose(dict(self.item, source_url='http://example.org'))

    def test_unsafe_or_ambiguous_batch_fails_closed(self):
        for change in [dict(public_id=self.second['public_id']), dict(public_id='gai-20261231-001'),
                       dict(unknown=True), dict(title='strictly confidential'), dict(event_action='update')]:
            with self.assertRaises(ValidationError):
                self.choose(dict(self.item, **change), self.second)

    def test_rejected_archive_cannot_block_next_day(self):
        data = dict(self.batch, items=[dict(self.item, source_url='http://example.org')])
        with patch('publishing.validate_public_batch.datetime') as clock:
            clock.now.return_value = datetime(2027, 1, 2)
            self.assertIsNone(publication_view(data, self.day, archive=True))
            self.assertEqual(publication_view(dict(self.batch, items=[]), self.day, archive=True)['items'], [])

    def test_historical_data_unchanged(self):
        old = {'batch_id':'20261230-0715', 'items':[]}
        self.assertIs(publication_view(old, '20261230'), old)

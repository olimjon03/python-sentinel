from threading import Event
import unittest
from unittest.mock import patch

from sentinel.batch import check_batch


class BatchTests(unittest.TestCase):
    def test_oversized_iterable_is_consumed_only_to_limit(self):
        def targets():
            for _ in range(101):
                yield 'https://a.example'
            self.fail('Consumed beyond the batch limit')

        with patch('sentinel.batch.check_url') as check:
            with self.assertRaises(ValueError):
                list(check_batch(targets()))
            check.assert_not_called()

    def test_stop_prevents_further_submissions(self):
        stop = Event()
        with patch('sentinel.batch.check_url', side_effect=lambda url, timeout: url) as check:
            results = check_batch(['https://a.example', 'https://b.example'], workers=1, stop=stop)
            self.assertEqual(next(results), 'https://a.example')
            stop.set()
            self.assertEqual(list(results), [])
            self.assertEqual(check.call_count, 1)

    def test_invalid_batch_never_starts_checks(self):
        with patch('sentinel.batch.check_url') as check:
            for options in ({'workers': 9}, {'timeout': 0}):
                with self.assertRaises(ValueError):
                    list(check_batch(['https://a.example'], **options))
            with self.assertRaises(ValueError):
                list(check_batch(['https://a.example', 'file:///tmp/test']))
            check.assert_not_called()

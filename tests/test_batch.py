from threading import Event
import unittest
from unittest.mock import patch

from sentinel.batch import check_batch


class BatchTests(unittest.TestCase):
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

    def test_oversized_iterable_stops_after_one_extra_target(self):
        def targets():
            for index in range(101):
                yield f'https://target{index}.example'
            self.fail('The batch consumed more than 101 targets.')

        with patch('sentinel.batch.check_url') as check:
            with self.assertRaisesRegex(ValueError, 'At most 100 targets'):
                next(check_batch(targets()))
            check.assert_not_called()

    def test_exact_limit_accepts_a_generator(self):
        targets = [f'https://target{index}.example' for index in range(100)]
        with patch('sentinel.batch.check_url', side_effect=lambda url, timeout: url) as check:
            results = list(check_batch(iter(targets)))
            self.assertCountEqual(results, targets)
            self.assertEqual(check.call_count, 100)

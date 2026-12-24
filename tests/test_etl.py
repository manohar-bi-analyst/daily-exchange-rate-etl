import sys
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from exchange_rate_etl import transform_data


class TransformTests(unittest.TestCase):
    def test_valid_rates(self):
        sample = {"date": "2026-12-22", "base": "USD", "rates": {"EUR": 0.85, "GBP": 0.74, "INR": 85.5}}
        result = transform_data(sample)
        self.assertEqual(len(result), 3)
        self.assertEqual(result[0], (date(2026, 12, 22), "USD", "EUR", Decimal("0.85")))

    def test_missing_currency(self):
        sample = {"date": "2026-12-22", "base": "USD", "rates": {"EUR": 0.85, "GBP": 0.74}}
        with self.assertRaises(ValueError):
            transform_data(sample)

    def test_nonpositive_rate(self):
        sample = {"date": "2026-12-22", "base": "USD", "rates": {"EUR": 0, "GBP": 0.74, "INR": 85.5}}
        with self.assertRaises(ValueError):
            transform_data(sample)


if __name__ == "__main__":
    unittest.main()

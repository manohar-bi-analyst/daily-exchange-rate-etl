"""Daily incremental exchange-rate ETL: public API -> raw JSON -> MySQL."""
import json
import logging
import os
import sys
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path

import mysql.connector
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "data" / "raw"
LOG_DIR = BASE_DIR / "logs"
API_URL = "https://api.frankfurter.dev/v1/latest"
BASE_CURRENCY = "USD"
TARGET_CURRENCIES = ("EUR", "GBP", "INR")


def setup_logging():
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=str(LOG_DIR / "etl_pipeline.log"),
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        force=True,
    )


def extract_data():
    logging.info("Starting API extraction")
    retry = Retry(total=3, backoff_factor=2, status_forcelist=[429, 500, 502, 503, 504])
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=retry))
        response = session.get(
            API_URL,
            params={"base": BASE_CURRENCY, "symbols": ",".join(TARGET_CURRENCIES)},
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
    logging.info("API extraction successful")
    return data


def save_raw_data(data):
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    path = RAW_DIR / f"exchange_rates_{timestamp}.json"
    with path.open("w", encoding="utf-8") as file:
        json.dump(data, file, indent=2)
    logging.info("Raw data saved: %s", path)
    return path


def transform_data(data):
    logging.info("Starting transformation")
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    published_date = date.fromisoformat(data["date"])
    base = data["base"].upper()
    if base != BASE_CURRENCY:
        raise ValueError(f"Unexpected base currency: {base}")
    rates = data["rates"]
    if not isinstance(rates, dict):
        raise ValueError("Rates must be a JSON object")
    records = []
    for currency in TARGET_CURRENCIES:
        if currency not in rates:
            raise ValueError(f"Missing currency: {currency}")
        try:
            rate = Decimal(str(rates[currency]))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid rate for {currency}") from exc
        if not rate.is_finite() or rate <= 0:
            raise ValueError(f"Rate must be finite and positive: {currency}")
        if rate >= Decimal("10000000000"):
            raise ValueError(f"Rate exceeds DECIMAL(18,8) capacity: {currency}")
        records.append((published_date, base, currency, rate))
    logging.info("Transformation completed: %d records", len(records))
    return records


def load_data(records):
    logging.info("Starting MySQL load")
    password = os.getenv("MYSQL_PASSWORD")
    if not password:
        raise ValueError("MYSQL_PASSWORD is missing from the process environment")
    connection = None
    cursor = None
    try:
        connection = mysql.connector.connect(
            host=os.getenv("MYSQL_HOST", "localhost"),
            port=int(os.getenv("MYSQL_PORT", "3306")),
            user=os.getenv("MYSQL_USER", "root"),
            password=password,
            database=os.getenv("MYSQL_DATABASE", "exchange_rate_db"),
        )
        cursor = connection.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS exchange_rates (
                rate_date DATE NOT NULL,
                base_currency VARCHAR(3) NOT NULL,
                target_currency VARCHAR(3) NOT NULL,
                exchange_rate DECIMAL(18,8) NOT NULL,
                loaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (rate_date, base_currency, target_currency)
            )
        """)
        cursor.executemany("""
            INSERT INTO exchange_rates
                (rate_date, base_currency, target_currency, exchange_rate)
            VALUES (%s, %s, %s, %s)
            ON DUPLICATE KEY UPDATE
                exchange_rate = exchange_rates.exchange_rate
        """, records)
        affected = cursor.rowcount
        connection.commit()
        logging.info("MySQL load successful. Affected rows: %d", affected)
        return affected
    except Exception:
        if connection is not None:
            connection.rollback()
        logging.exception("MySQL load failed")
        raise
    finally:
        if cursor is not None:
            cursor.close()
        if connection is not None and connection.is_connected():
            connection.close()


def main():
    setup_logging()
    logging.info("ETL pipeline started")
    print("Starting daily exchange rate ETL...")
    try:
        data = extract_data()
        raw_path = save_raw_data(data)
        records = transform_data(data)
        affected = load_data(records)
        logging.info("ETL pipeline completed successfully")
        print(f"ETL PIPELINE COMPLETED SUCCESSFULLY | API date: {data['date']}")
        print(f"Processed: {len(records)} | MySQL affected rows: {affected}")
        print(f"Raw JSON: {raw_path}")
        print(f"Log: {LOG_DIR / 'etl_pipeline.log'}")
        return 0
    except Exception as exc:
        logging.exception("ETL pipeline failed")
        print(f"ETL PIPELINE FAILED: {exc}", file=sys.stderr)
        print(f"See log: {LOG_DIR / 'etl_pipeline.log'}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())

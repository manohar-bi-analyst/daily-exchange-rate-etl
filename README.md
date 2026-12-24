# Automated Exchange Rate ETL Pipeline

A self-study Data Engineering portfolio project using **Python, a public REST API, MySQL, and Windows Task Scheduler**. The pipeline retrieves published exchange rates, saves the raw JSON response, validates records, and incrementally inserts new date/currency pairs into MySQL without duplicates.

## Architecture

`Frankfurter API → Python extraction → raw JSON archive → validation → MySQL exchange_rates table → SQL analysis`

Windows Task Scheduler runs `exchange_rate_etl.py` daily. Execution details and errors are written to `logs/etl_pipeline.log`.

## Features

- Pulls USD exchange rates for EUR, GBP, and INR from the [Frankfurter API](https://frankfurter.dev/v1/).
- Saves each API response as a timestamped raw JSON file.
- Validates dates, currency codes, and positive finite exchange rates.
- Uses a composite MySQL primary key `(rate_date, base_currency, target_currency)` to prevent duplicate records.
- Preserves previously loaded values on reruns (insert-only incremental loading).
- Retries transient API failures, rolls back failed database transactions, and logs errors.
- Supports unattended daily execution with Windows Task Scheduler.

**Note:** The API returns the latest *published working-day* rates, so running daily does not necessarily add rows daily. Existing values are not refreshed if a published rate is revised.

## Tech stack

Python 3, Requests, MySQL Connector/Python, MySQL, Windows Task Scheduler, Git/GitHub.

## Repository layout

```text
exchange-rate-etl/
├── exchange_rate_etl.py
├── schema.sql
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── LICENSE
├── data/
│   └── raw/
│       └── .gitkeep
├── logs/
│   └── .gitkeep
└── tests/
    └── test_etl.py
```

## Setup

### 1. Clone and install dependencies

```powershell
git clone https://github.com/YOUR_USERNAME/exchange-rate-etl.git
cd exchange-rate-etl
python -m pip install -r requirements.txt
```

### 2. Create the database

Open `schema.sql` in MySQL Workbench and execute it. This creates the `exchange_rate_db` database and `exchange_rates` table.

### 3. Configure credentials

The script reads `MYSQL_PASSWORD` from the process environment. Do **not** store your real password in the script, `.env.example`, or GitHub.

For a one-time manual run in PowerShell:

```powershell
$env:MYSQL_PASSWORD = Read-Host 'Enter MySQL password' -MaskInput
python .\exchange_rate_etl.py
```

Optional variables: `MYSQL_HOST` (default `localhost`), `MYSQL_PORT` (default `3306`), `MYSQL_USER` (default `root`), and `MYSQL_DATABASE` (default `exchange_rate_db`).

### 4. Verify MySQL records

```sql
SELECT * FROM exchange_rate_db.exchange_rates ORDER BY rate_date DESC;
SELECT COUNT(*) AS total_records FROM exchange_rate_db.exchange_rates;
```

Run the script twice while the API publishes the same rate date. The second run should not increase the row count.

### 5. View logs

```powershell
Get-Content .\logs\etl_pipeline.log -Tail 30
```

### 6. Schedule on Windows

1. Open Task Scheduler (`taskschd.msc`) and create a daily task.
2. Action: **Start a program**.
3. **Program/script:** the full path returned by `python -c "import sys; print(sys.executable)"`.
4. **Add arguments:** full quoted path to `exchange_rate_etl.py`.
5. **Start in:** the repository directory (without quotes).
6. Ensure the scheduled user/process can access MySQL credentials and the MySQL server is running.
7. Test **Run**, then verify the task result and the new log timestamp.

**Credential security:** A temporary PowerShell `$env:` variable is not automatically available to Task Scheduler. For unattended production jobs, use a suitable secure credential solution. Avoid committing secrets or putting plaintext passwords in task arguments.

## Data model

| Column | Type | Purpose |
|---|---|---|
| rate_date | DATE | Published API rate date |
| base_currency | VARCHAR(3) | USD |
| target_currency | VARCHAR(3) | EUR, GBP, INR |
| exchange_rate | DECIMAL(18,8) | Units of target currency per USD |
| loaded_at | TIMESTAMP | Initial insertion timestamp |

Primary key: `(rate_date, base_currency, target_currency)`.

## Incremental loading

The pipeline uses `INSERT ... ON DUPLICATE KEY UPDATE exchange_rate = exchange_rates.exchange_rate`. New keys are inserted; existing keys are left unchanged. This makes repeated runs idempotent for the same API date and currency pairs. The database constraint, not Python alone, enforces uniqueness.

## Error handling and observability

- HTTP timeout, status checks, and retries for temporary server/rate-limit failures.
- Validation rejects missing currencies, invalid dates, and nonpositive/nonfinite rates.
- Database errors trigger a transaction rollback.
- Logs record the extraction, transformation, loading stages, and tracebacks.
- Exit code `0` means success; nonzero indicates failure.

## Run tests

```powershell
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
```

## Example analysis

```sql
SELECT rate_date, target_currency, exchange_rate
FROM exchange_rate_db.exchange_rates
ORDER BY rate_date DESC, target_currency;
```

## Portfolio scope and future improvements

This is a **self-study project** using public exchange-rate data, not a client-delivered pipeline. Future improvements could include historical backfills, a separate ingestion audit table, automated CI tests, alerting, and a dashboard. The current pipeline uses insert-only semantics; revisions require an explicit upsert strategy.

## Sources

- [Frankfurter API documentation](https://frankfurter.dev/v1/)
- [MySQL INSERT ... ON DUPLICATE KEY UPDATE](https://dev.mysql.com/doc/refman/8.4/en/insert-on-duplicate.html)
- [MySQL Connector/Python documentation](https://dev.mysql.com/doc/connector-python/en/)

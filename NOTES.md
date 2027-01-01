I prioritized firm isolation, exact amounts and safe retries because errors here distort client balances.
Every movement affects one client. A transfer records one external leg and may produce a negative balance.
Pre-register opaque client references. Stable source and external ID are required per firm. Changed IDs can bypass deduplication.
USD, EUR, IDR and GBP use two decimal places. JPY uses zero. Use text for long amounts and identifiers in Excel.
Reports use effective dates. Late imports can change past reports. Reversals offset the original category on the UTC reversal date.
Only admins can reverse and inspect audit logs. Support can confirm a reference. SQLite file access remains a trust boundary.
Uploads are synchronous and capped at 5 MiB, 32 MiB expanded and 5,000 rows. Limit request bodies at the proxy before parsing.
At 100× load SQLite's single writer and aggregate scans would bottleneck. Move to PostgreSQL, queued imports and reconciled rollups.
Skipped FX, fraud thresholds, exports and per-firm rate limits to focus on integrity. Demo keys need production rotation and secure storage.

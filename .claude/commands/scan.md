# Scan tracked event pages

Call `start_scan(with_aggregators=false)`, then poll `get_scan_status(job_id)`
until the job is `complete` or `failed`.

Report the terminal job row. If the user also asked for the dashboard, call
`get_dashboard_url()` after the scan completes.

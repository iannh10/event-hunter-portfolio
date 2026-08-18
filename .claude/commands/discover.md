# Discover new conferences

Call `start_scan(with_aggregators=true)`, then poll `get_scan_status(job_id)`
until the job is `complete` or `failed`.

This is an on-demand directory discovery pass. Report the terminal job row,
including `events_found` and any error. If the user also asked for the
dashboard, call `get_dashboard_url()` after discovery completes.

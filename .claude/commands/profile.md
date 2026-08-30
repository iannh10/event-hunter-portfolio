# Manage targeting profiles

Use the local `event-hunter` MCP server for targeting-profile operations.

- Create or save criteria with `create_targeting_profile(...)`.
- Update an existing profile with `update_targeting_profile(profile_id, ...)`.
- List profiles with `list_targeting_profiles()`.
- Show a profile and its matched events with `get_targeting_profile(profile_id)`.
- Delete a profile with `delete_targeting_profile(profile_id)`.
- For a profile-scoped discovery pass, resolve the profile ID first, call
  `start_scan(with_aggregators=true, profile_id=...)`, and poll
  `get_scan_status(job_id)` until it reaches `complete` or `failed`.

Profiles are U.S.-focused and can constrain industries, states, event types,
audiences, dates, and exclusions. Report the terminal scan job and profile
match count; do not claim a scan succeeded without a completed job response.

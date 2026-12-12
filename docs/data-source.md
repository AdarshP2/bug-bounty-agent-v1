# Bounty data source

## Upstream

The project reads the public
[`AdarshP2/bounty-targets-data`](https://github.com/AdarshP2/bounty-targets-data)
repository's `main` branch at runtime. Expected JSON URLs are:

```text
https://raw.githubusercontent.com/AdarshP2/bounty-targets-data/main/data/bugcrowd_data.json
https://raw.githubusercontent.com/AdarshP2/bounty-targets-data/main/data/hackerone_data.json
https://raw.githubusercontent.com/AdarshP2/bounty-targets-data/main/data/intigriti_data.json
https://raw.githubusercontent.com/AdarshP2/bounty-targets-data/main/data/yeswehack_data.json
```

The upstream repository also publishes `domains.txt` and `wildcards.txt`.
Those lists flatten program scope data and must not be used by themselves to
authorize testing: a wildcard can overlap with an explicit exclusion, and the
flattened files do not retain program rules, rewards, or enrollment state.

## Platform differences

The current snapshots contain raw platform records, not one consistent
opportunity schema:

- **HackerOne:** `submission_state`, `offers_bounties`, response metrics, and
  structured assets. Asset records can distinguish eligibility for submission
  from eligibility for a bounty and include maximum severity. The snapshot
  does not provide a uniform payout amount.
- **Bugcrowd:** program `safe_harbor`, disclosure and management metadata,
  `max_payout`, and detailed in/out scope records. The snapshot does not
  consistently provide payout currency or minimum payout.
- **Intigriti:** status and confidentiality level, TAC and two-factor
  requirements, min/max bounty objects with currency, and scope descriptions
  with impact tiers. The crawler currently filters to public, open programs
  without TAC or two-factor requirements.
- **YesWeHack:** public/disabled/managed flags, numeric min/max bounty values,
  and typed scope records. The snapshot does not consistently specify currency.

In the normalized model, absent or unrepresented information remains unknown
(`None`). Do not infer a currency, bounty availability, or permission where
the source does not state it. For authoritative action, consult the platform's
current program page and rules.

The project does not vendor the snapshots, avoiding stale committed data and
large files. Each command fetches current data from the default branch and
surfaces network, decoding, and schema errors rather than silently falling
back to empty results.

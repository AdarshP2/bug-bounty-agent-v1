# Bounty data source

## Universal opportunity feed

The website's primary product endpoint is now `POST /api/opportunities`. It
uses a provider-neutral model so ATS listings, remote jobs, public-sector
roles, creator work, and specialized bounty sources can be ranked together.
See [the opportunity feed design](opportunity-feed.md) for the normalization,
attribution, freshness, and source-policy rules.

## Vetted source catalog

The read-only `GET /api/sources` endpoint exposes the sources that the product
knows about and their policy state. The useful source families are:

- **Active public feeds:** Remotive, GitHub Issues, Opire, and the existing
  public bounty snapshots.
- **ATS-backed employer careers:** Greenhouse, Lever, Ashby, Workday,
  SmartRecruiters, SuccessFactors, and similar providers supported by
  [ATS Scrapers](https://github.com/kalil0321/ats-scrapers). These provide much
  better employer, country, remote, posted-time, and direct-application fields
  than broad search-page scraping.
- **Public employment services:** USAJOBS, EURES, Job Bank Canada, and
  MyCareersFuture, subject to each service's API or redistribution policy.

The project does not treat Naukri, Glassdoor, Upwork, LinkedIn, or any
login-protected/anti-automation board as an ingestible source without written
permission or an official API. `mcp-read-website-fast` can be useful for a
human-directed, permitted page read, but it is not a source license and is not
used as a public Lambda scraping proxy. Its own documentation notes that some
sites block automation and JavaScript-heavy pages are not supported.

Every future adapter must preserve the original application URL, source name,
country/remote evidence, posted and fetched timestamps, attribution, and a
source-specific retention/rate-limit policy.

## Recommended expansion: ATS Scrapers

For broader job coverage, use the public
[`kalil0321/ats-scrapers`](https://github.com/kalil0321/ats-scrapers) dataset as
an ingestion input, not as a live scraper behind a user request. Its normalized
schema includes an employer, title, direct URL, ATS identity, location/remote
signals, compensation fields, and posted/fetched timestamps. That is a much
better foundation for a general side-income scout than a hard-coded list of
platform names.

The safe ingestion design is:

1. A scheduled job downloads a pinned release or documented export into a
   quarantine area.
2. Schema validation rejects malformed rows, unsafe URLs, missing source
   identity, and records outside the freshness window.
3. Deduplication uses the source/ATS identifier and canonical URL.
4. Only a small last-known-good, normalized snapshot is published to the
   private feed cache.
5. The UI exposes source, direct link, posted date, fetched date, remote scope,
   and a verification checklist for every result.

Do not import the full multi-million-row dataset into Lambda or silently
redistribute records without checking the source's license and attribution
requirements. The first production slice should be recent remote/contract/
freelance roles, with source health and freshness visible to users.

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

## Opire reward feed

`opire_data_source.py` reads the public `https://api.opire.dev/rewards`
endpoint without credentials or write operations. The adapter converts
`pendingPrice` from `USD_CENT` to USD and preserves other units verbatim rather
than guessing an exchange rate. It returns aggregate counts from
`claimerUsers` and `tryingUsers`, never the user records themselves.

The response observed during implementation did not include an explicit
open/claimable status. Treat listed rewards, amounts, and user counts as
unverified evidence; check the current Opire listing, funding, eligibility,
claim status, acceptance criteria, and payout terms before doing any work.
The MCP tool intentionally does not claim, submit, or accept anything.

## Himalayas India feed

`himalayas_data_source.py` uses Himalayas' documented public JSON search API
with `country=India` during the scheduled refresh. The adapter preserves the
Himalayas application link, maps the source employment type and salary fields,
and records `India / remote` as the source-filtered location evidence. This
provides a useful India slice for full-time and contract remote work without
scraping Naukri or Glassdoor.

Himalayas permits use in an application under its API terms when the original
application link is kept unchanged and Himalayas is visibly attributed. The
feed is cached server-side and is never called directly from browser code.
Expired or suspicious listings must still be verified on the source page.

## Remotive job feed

`remotive_data_source.py` reads the fixed public endpoint
`https://remotive.com/api/remote-jobs`; it does not fetch caller-supplied URLs.
The adapter normalizes the source's job ID, title, employer, direct listing
URL, category, job type, candidate location, salary, publication timestamp,
and text used for local profile matching. The MCP response omits the full job
description.

Remotive's published API terms require credit and a link to the original
Remotive listing, say data is delayed 24 hours, advise at most four requests
per day, and prohibit using listings to collect signups/email addresses. The
client therefore includes attribution and direct links, does not gate results
behind signup, and caches a successful feed response for six hours per process.
On the AWS Lambda deployment, a private, encrypted S3 object caches only the
public feed for 12 hours across Lambda cold starts, limiting a shared service
to at most two refresh attempts per day during normal operation. If that cache
is unavailable, the hosted API fails closed rather than bypassing it and
repeatedly contacting Remotive. The Lambda role can read/write only this one
cache object; it never contains user profiles or credentials. See the
[Remotive API terms and documentation](https://github.com/remotive-com/remote-jobs-api).

The feed does not establish that a position remains open, that the employer is
legitimate, or that a user has work authorization or visa eligibility. Treat
location text as employer-provided evidence, not an immigration assessment.
Verify all role, eligibility, compensation, and application details on the
original employer listing. The deterministic fit score ranks a shortlist; it
does not estimate the chance of being hired.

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
large files. Each command uses a valid cache entry or fetches from its upstream
source, surfacing network, decoding, and schema errors rather than silently
falling back to empty results. The CLI and MCP service cache successful
responses in process memory: bounty snapshots for 15 minutes, GitHub issue
searches for 3 minutes, Opire for 5 minutes, and the Remotive feed for 6 hours.
The Lambda website additionally uses the private S3 feed cache described
above. In-process cache entries are bounded and copied before returning, so
callers cannot mutate the cached value. Errors are not cached. A process
restart clears only the in-memory cache; source fetch timestamps remain
attached where the source exposes them, so clients can see when cached data
was retrieved.

This deliberately avoids a second database or Redis just to cache public data.
If the service later runs multiple instances or needs shared refresh jobs, move
only source snapshots to a shared cache after measuring the Neon and upstream
request costs. User profiles and application records must never use this
public-data cache.

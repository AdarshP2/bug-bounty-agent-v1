# Universal opportunity feed

Open Work Scout now exposes a provider-neutral endpoint:

```text
POST /api/opportunities
```

Example request:

```json
{
  "skills": ["customer support", "writing"],
  "sectors": ["education"],
  "locations": ["India", "remote"],
  "job_types": ["part-time"],
  "limit": 10
}
```

The response contains compact opportunity records with a direct application
URL, source attribution, freshness information, a deterministic fit score, and
review notes. Full source descriptions and raw provider payloads are not
returned to the browser.

## ATS Scrapers integration

[`kalil0321/ats-scrapers`](https://github.com/kalil0321/ats-scrapers) is an
ingestion input, not a dependency of the Lambda request path. It covers many
ATS platforms and publishes a daily dataset. The repository documents its code
as MIT-licensed and its hosted snapshot as CC0, while noting that the original
employer postings retain their own rights.

The ingestion process should:

1. Read a selected source slice or an approved employer feed.
2. Normalize rows with `normalize_ats_job`.
3. Deduplicate by canonical application URL.
4. Drop rows without an HTTPS application URL or a usable title/company.
5. Add `fetched_at`, source attribution, and trust metadata.
6. Write the compact result to the private S3 object
   `public-feed/opportunities-v1.json`.

The Lambda API reads that object when present. Until it is seeded, it safely
falls back to the existing Remotive cache so the deployed product remains
functional.

Do not run the complete scraper fleet in a request handler. Refresh it on a
scheduled ingestion job, retain only fields needed for discovery, and keep a
per-source policy that records permission, attribution, rate limits, and
removal contact. Do not bypass authentication, CAPTCHAs, robots restrictions,
or provider terms.

## Source policy

Every normalized record should retain:

- `source`
- `attribution`
- original application URL
- publication and fetch timestamps
- expiry/last-seen state in the ingestion store
- a source trust score

The product is a discovery and ranking service. It does not guarantee that a
listing is open, that an employer is legitimate, or that compensation will be
paid. Users must verify the original listing before applying.

# Source catalog and location policy

Open Work Scout is a source-aware discovery service, not a general web
scraper. `GET /api/sources` is the machine-readable inventory used by the
product and documents which sources are active, planned, or restricted.

## Selection rules

1. Prefer a documented API, RSS feed, ATS endpoint, or licensed snapshot.
2. Preserve the original employer/application URL and attribution.
3. Reject records without a safe HTTPS URL, title, organization, or source
   identity.
4. Store source-provided location and remote labels as evidence; do not infer
   visa, work-authorisation, or legal eligibility.
5. Deduplicate by source identifier and canonical URL.
6. Refresh on a schedule with per-source rate limits; never crawl in the user
   request path.

## Location matching

Search preferences accept multiple comma-separated locations. Matching is
conservative and understands common aliases such as `USA`/`United States`,
`UK`/`United Kingdom`, and `Worldwide`/`Remote`. It avoids substring mistakes
such as treating `US` as a match for `Australia`. A match improves ranking and
adds evidence; it is not a guarantee that the user may legally work there.

## Planned ingestion boundary

ATS Scrapers and its hosted dataset are the preferred expansion path because
they normalize many ATS providers and retain source timestamps. Start with a
small, recent slice of remote, contract, freelance, part-time, and public
employment listings. Validate and deduplicate it in a scheduled job before
publishing the private S3 snapshot. Do not load the full dataset into Lambda or
silently redistribute restricted job-board content.

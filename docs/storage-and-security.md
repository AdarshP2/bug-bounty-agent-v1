# Storage and tenant isolation

## Current website

The public website is stateless and read-only. It does not create accounts,
store user profiles or search history, connect to a database, or accept model,
GitHub, or database credentials. Search preferences are sent over HTTPS for one
request, used in memory to rank public listings, and are not written to
application logs.

The AWS deployment uses a private, encrypted S3 object only for the public
Remotive feed. The Lambda role can read and write that one object; it cannot
read user data because none is stored. The S3 bucket is not public.

## Recommended future database: DynamoDB

For an AWS-hosted version that later needs saved profiles, conversations, or
application tracking, prefer DynamoDB over adding Neon as a second cloud
provider. DynamoDB is AWS's managed NoSQL key-value/document database; its
on-demand capacity mode fits intermittent serverless traffic without a
provisioned database server. It is not relational SQL: data layout and indexes
must be designed around the queries the app actually needs.

An initial tenant-safe layout can use a `WorkScoutData` table with a composite
key:

- `PK`: a server-derived tenant key such as `USER#<internal-user-id>`.
- `SK`: a typed record key such as `PROFILE`, `CONVERSATION#<id>`,
  `MESSAGE#<conversation-id>#<timestamp>#<id>`, or `APPLICATION#<id>`.
- Message items may have an `expires_at` TTL attribute for the existing
  30-day retention goal. DynamoDB TTL deletion is asynchronous, so history
  queries must also exclude expired records.
- Add secondary indexes only for demonstrated access patterns, such as
  listing a user's applications by status. Do not copy entire chat histories
  into every request; keep compact summaries and a bounded recent window.

DynamoDB does not provide PostgreSQL row-level security. The backend must
authenticate each request and derive the partition key from a verified
identity/session—not from request JSON, browser state, or model output. Enforce
ownership in every key condition and write, use conditional updates for state
changes, and test cross-user access denial. Keep IAM permissions limited to
the app's table and required actions. Enable encryption at rest, use TLS,
avoid logging request bodies, and provide user export/deletion before storing
personal data.

Do not create a DynamoDB table for the current anonymous discovery site: it
does not need user persistence, and an unused table adds cost and attack
surface. Implement and test authentication, consent, ownership checks, export,
and deletion before enabling saved profiles or conversations. DynamoDB
on-demand capacity can still incur charges; set AWS Budgets before launch.

## Legacy Neon proposal

`migrations/0001_neon_schema.sql` is an earlier, unapplied PostgreSQL proposal
from before the AWS Lambda direction was selected. Do not apply it to Neon or
use it alongside a future DynamoDB implementation without an explicit
architecture decision. The current website has no database integration.

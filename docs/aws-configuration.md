# AWS configuration

## Current application architecture

The production application is intentionally stateless:

```text
Public HTTPS request
        |
        v
API Gateway HTTP API (throttled)
        |
        v
Lambda / Mangum / Starlette
        |
        v
Private S3 object: public-feed/remotive-jobs-v1.json
```

The S3 bucket contains only publicly available Remotive listings. It is
encrypted at rest, blocks public access, expires old objects, and is limited
by the Lambda role to the single cache object. No user profiles, search
preferences, credentials, or application history are stored.

## Local AWS access

Use IAM Identity Center rather than root credentials or long-lived access keys:

```sh
aws configure sso --profile work-scout
aws sso login --profile work-scout
aws sts get-caller-identity --profile work-scout
sam build --use-container --template-file template.yaml
sam deploy --guided --profile work-scout --region ap-south-1
```

Review the stack name, region, API throttles, IAM capability request, and
expected charges before confirming a deployment. Create an AWS Budget alert
before using the account; a budget alert does not itself cap spending.

## CI/CD access

GitHub Actions does not use AWS access keys. The repository has the GitHub OIDC
provider and a deployment role named `GitHubActionsOpenWorkScoutDeploy`. Its
trust policy is restricted to this repository's `production` environment (with
the `main` branch as a tightly scoped fallback). The workflow uses the role ARN
directly; an ARN identifies a role and is not a credential, so no AWS secret is
needed for this value.

The `production` environment is limited to protected branches, and `main`
requires pull-request approval and the `test-and-scan` check. The deployment
workflow builds with SAM's Linux container and updates only the existing
`open-work-scout` stack.

If the stack is recreated or its physical resource names change, review the
OIDC role policy before deploying. Do not broaden it to administrator access
just to bypass a failed deployment.

## Database decision

There is no database in the current AWS stack. The application does not need
one because it is anonymous, read-only, and request-scoped. The S3 cache is not
a user-data store and must not be repurposed for profiles or conversations.

If persistence is added later, use a separate design and deployment change:

- authenticate users before storing any personal data;
- derive tenant keys from verified identity, never request JSON;
- use DynamoDB on-demand capacity for serverless traffic;
- enable encryption and TTL where appropriate;
- enforce ownership with conditional writes and tests;
- add export and deletion flows before launch;
- grant the Lambda role only the table actions and table ARN it needs.

See [`storage-and-security.md`](storage-and-security.md) for the proposed
DynamoDB key design and the legacy, unapplied Neon proposal.

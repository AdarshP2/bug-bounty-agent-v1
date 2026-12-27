# CI/CD and branch protection

`main` is the production source of truth. New work should use a feature branch
and merge through a pull request after the CI workflow passes.

The production workflow deploys only from `main` and authenticates to AWS with
GitHub OIDC. The workflow targets
`arn:aws:iam::961341535452:role/GitHubActionsOpenWorkScoutDeploy` explicitly. A
role ARN is not a credential, and keeping it in the workflow avoids a stale
repository secret selecting the wrong AWS role. The AWS role trusts only this
repository's `production` environment subject, while GitHub restricts that
environment to protected branches. The role is scoped to the existing
CloudFormation stack, SAM artifact prefix, Lambda function, API Gateway
resources, and Lambda execution role; it is not an account administrator role.

Recommended repository settings for `main`:

- Require a pull request before merging.
- Require at least one approval.
- Require the `test-and-scan` status check.
- Require branches to be up to date before merging.
- Disallow force pushes and branch deletion.
- Restrict production environment deployment to approved maintainers.

Do not maintain a second branch containing intentionally different application
code. A protected `main` plus reviewed feature branches keeps the deployed code
auditable and prevents production drift.

The current deployment target is the `open-work-scout` stack in `ap-south-1`.
Local deployments use an AWS IAM Identity Center profile; CI uses short-lived
OIDC credentials. Never replace either with committed access keys.

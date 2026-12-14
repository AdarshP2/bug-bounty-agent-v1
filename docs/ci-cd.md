# CI/CD and branch protection

`main` is the production source of truth. New work should use a feature branch
and merge through a pull request after the CI workflow passes.

The production workflow deploys only from `main` and authenticates to AWS with
GitHub OIDC. Configure the repository's `production` environment with the
secret `AWS_DEPLOY_ROLE_ARN`. The role trust policy must restrict the GitHub
subject to this repository's `main` branch and grant only the permissions needed
to deploy this stack.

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

# Security policy

## Supported deployment

Production deployments must come from `main` through the protected GitHub Actions
workflow. Feature branches are for development and pull requests only.

The deployment workflow uses GitHub Actions OIDC. Do not add AWS access keys,
session tokens, `.env` files, SAM build output, or local AWS profiles to Git.

## Reporting a vulnerability

Please report security issues privately to the repository maintainers rather than
opening a public issue. Include a description, affected component, reproduction
steps, and impact. Do not include credentials or personal data in the report.

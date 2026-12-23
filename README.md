# Sample AWS Continuum Scripts

Small Python utilities for working with AWS Continuum, including Continuum for Code Vulnerabilities (CCV).

| Script | Description |
|---|---|
| [`csc_scan_code_artifact`](csc_scan_code_artifact/) | Checks every package version in an AWS CodeArtifact, Google Artifact Registry, or JFrog Artifactory repository against Continuum Supply Chain decisions and reports those not allowed. Can unlist them in CodeArtifact. |
| [`github_org_to_ccv`](github_org_to_ccv/) | Creates a Continuum for Code Vulnerabilities environment for each repository in a GitHub organization. |

Each script is a standalone [uv](https://docs.astral.sh/uv/) project with its own `pyproject.toml`. See its README for setup and usage.

## Security

See [CONTRIBUTING](CONTRIBUTING.md#security-issue-notifications) for more information.

## License

This library is licensed under the MIT-0 License. See the LICENSE file.

# csc-scan-code-artifact

Checks every package version in an AWS CodeArtifact repository against the Continuum Supply Chain (CSC) package decision API and reports the ones that are not allowed.

## What it does

1. Lists all packages in the given CodeArtifact domain and repository (`ListPackages`).
2. Lists all versions of each package (`ListPackageVersions`) and builds a package URL (purl) for each, in the form `pkg:<format>/<package>@<version>`, for example `pkg:npm/lodash@4.17.21`.
3. Calls Continuum `CreatePackageDecision` for each purl, with a progress bar.
4. Prints a table of every purl whose decision is not `ALLOW`, with these columns:

| Column | Source field |
|---|---|
| `purl` | The package URL that was evaluated |
| `decision` | `evaluatedAction` |
| `mode` | `enforcementMode` |
| `reason` | `reason` |

If every package is allowed, the table is empty.

The script only reads from CodeArtifact. It does not modify the repository.

## Requirements

- Python 3.15 or later and [uv](https://docs.astral.sh/uv/)
- An AWS CLI profile with credentials for the account that owns the CodeArtifact domain and Continuum
- Permissions for `codeartifact:ListPackages`, `codeartifact:ListPackageVersions`, and `continuum:CreatePackageDecision`

## Setup

```bash
cd csc_scan_code_artifact
uv sync
```

## Usage

```bash
uv run csc-scan-code-artifact --domain <domain> --repository <repository> [--profile <profile>] [--region <region>]
```

| Option | Required | Default | Description |
|---|---|---|---|
| `--domain` | Yes | | CodeArtifact domain name. |
| `--repository` | Yes | | CodeArtifact repository name. |
| `--profile` | No | `default` | AWS CLI profile name. |
| `--region` | No | `us-east-1` | AWS region used for both the CodeArtifact and Continuum clients. |

## Example

```bash
uv run csc-scan-code-artifact --domain never-winter --repository npm-store --profile never-winter
```

Output has this shape (values are illustrative):

```
Running Continuum Supply Chain Decision Matrix
100%|██████████| 1250/1250 [01:12<00:00, 17.3it/s]
+------------------------------+------------+--------+------------------------------+
| purl                         | decision   | mode   | reason                       |
+==============================+============+========+==============================+
| pkg:npm/example-pkg@1.0.0    | DENY       | ...    | ...                          |
+------------------------------+------------+--------+------------------------------+
```

## Known limitations

- The purl does not include the npm scope. For a scoped package such as `@scope/name`, the script lists versions correctly (it passes the namespace to CodeArtifact) but evaluates `pkg:npm/name@version`, not `pkg:npm/%40scope/name@version`.
- Every version triggers one `CreatePackageDecision` call, so large repositories take a while.

## Troubleshooting

- `ExpiredTokenException`: refresh your credentials (for example `aws sso login --profile <profile>`) and pass `--profile`.
- `ResourceNotFoundException` on `ListPackageVersions`: check that `--domain` and `--repository` match the profile's account and region.

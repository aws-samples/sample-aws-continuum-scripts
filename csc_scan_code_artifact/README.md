# csc-scan-code-artifact

Checks every published package version in an AWS CodeArtifact repository against the Continuum Supply Chain (CSC) package decision API, reports the ones that are not allowed, and optionally unlists them.

## What it does

1. Lists all packages in the given CodeArtifact domain and repository (`ListPackages`).
2. Lists the versions of each package with status `Published` (`ListPackageVersions`), with a progress bar over packages. Versions that are already unlisted, archived, or deleted are skipped. For each version it builds a package URL (purl) in the form `pkg:<format>/<package>@<version>`, for example `pkg:npm/lodash@4.17.21`.
3. Calls Continuum `CreatePackageDecision` for each purl, with a second progress bar.
4. Prints a table of every purl whose decision is not `ALLOW`, with these columns:

| Column | Source field |
|---|---|
| `purl` | The package URL that was evaluated |
| `decision` | `evaluatedAction` |
| `mode` | `enforcementMode` |
| `reason` | `reason` |

5. If any version is not allowed, asks `Unlist these N package version(s) in CodeArtifact? [y/N]:`.
   - `y` or `yes`: sets the status of every listed version to `Unlisted` (`UpdatePackageVersionsStatus`), in batches of up to 100 versions per package. Any failure is printed with its error code. Unlisted versions stay in the repository but are no longer returned to package managers.
   - Anything else, including an empty answer or closed stdin: exits without changing the repository.

If every version is allowed, the table is empty, no question is asked, and the script exits.

The script modifies the repository only if you answer yes.

## Requirements

- Python 3.15 or later and [uv](https://docs.astral.sh/uv/)
- An AWS CLI profile with credentials for the account that owns the CodeArtifact domain and Continuum
- Permissions for `codeartifact:ListPackages`, `codeartifact:ListPackageVersions`, `codeartifact:UpdatePackageVersionsStatus` (only needed if you answer yes to the unlist prompt), and `continuum:CreatePackageDecision`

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
Getting Package Versions...
Listing versions: 100%|██████████| 310/310 [00:48<00:00, 6.4pkg/s]

Running Continuum Supply Chain Decision Matrix...
Analyzing packages: 100%|██████████| 1250/1250 [01:12<00:00, 17.3pkg/s]
+------------------------------+------------+--------+------------------------------+
| purl                         | decision   | mode   | reason                       |
+==============================+============+========+==============================+
| pkg:npm/example-pkg@1.0.0    | DENY       | ...    | ...                          |
+------------------------------+------------+--------+------------------------------+
Unlist these 1 package version(s) in CodeArtifact? [y/N]: y
Unlisted 1 package version(s).
```

## Known limitations

- Every version triggers one `CreatePackageDecision` call, so large repositories take a while.
- Versions are listed one package at a time, so the "Listing versions" phase is also slow on repositories with many packages. There is no output during the initial package listing.
- Only `Published` versions are scanned. Versions in other states (`Unfinished`, `Unlisted`, `Archived`, `Disposed`, `Deleted`) are not checked.
- The unlist prompt covers all reported versions at once. There is no way to select a subset or skip the prompt with a flag.

## Troubleshooting

- `ExpiredTokenException`: refresh your credentials (for example `aws sso login --profile <profile>`) and pass `--profile`.
- `ResourceNotFoundException` on `ListPackageVersions`: check that `--domain` and `--repository` match the profile's account and region.

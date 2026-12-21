# csc-scan-code-artifact

Checks every package version in an artifact repository against the Continuum Supply Chain (CSC) package decision API and reports the ones that are not allowed. Supported repositories are AWS CodeArtifact, Google Artifact Registry, and JFrog Artifactory. For AWS CodeArtifact the script can also unlist the reported versions.

## What it does

1. Lists the packages and versions in the repository you select with `--type`. See [Supported repositories](#supported-repositories) for how each one is read. A progress bar shows version lookups for AWS and GCP.
2. Builds a package URL (purl) for each version, in the form `pkg:<type>/<package>@<version>`, for example `pkg:npm/lodash@4.17.21`.
3. Calls Continuum `CreatePackageDecision` for each purl, with a second progress bar. Continuum is always called with the AWS profile from `--aws-profile`, whichever repository type you scan.
4. Prints a table of every purl whose decision is not `ALLOW`, with these columns:

| Column | Source field |
|---|---|
| `purl` | The package URL that was evaluated |
| `decision` | `evaluatedAction` |
| `mode` | `enforcementMode` |
| `reason` | `reason` |

5. If any version is not allowed:
   - **AWS:** asks `Unlist these N package version(s) in CodeArtifact? [y/N]:`.
     - `y` or `yes`: sets the status of every listed version to `Unlisted` (`UpdatePackageVersionsStatus`), in batches of up to 100 versions per package. Any failure is printed with its error code. Unlisted versions stay in the repository but are no longer returned to package managers.
     - Anything else, including an empty answer or closed stdin: exits without changing the repository.
   - **GCP and JFrog:** no question is asked, because neither has an unlisted state. The script prints that unlisting is not supported and that no versions were changed.

If every version is allowed, the table is empty, no question is asked, and the script exits.

The script modifies a repository only for `--type aws`, and only if you answer yes.

## Supported repositories

| `--type` | Repository | How versions are listed | Package formats | Unlist |
|---|---|---|---|---|
| `aws` | AWS CodeArtifact | `ListPackages`, then `ListPackageVersions` for each package. Only versions with status `Published` are scanned. | Every format CodeArtifact reports | Yes |
| `gcp` | Google Artifact Registry | `ListPackages`, then `ListVersions` for each package. | Go, Maven, npm, Python | No |
| `jfrog` | JFrog Artifactory | One storage API call lists every file in the repository, and package names and versions are parsed from the file names. | Cargo, Go, Maven, npm, NuGet, PyPI, RubyGems | No |

Notes by repository:

- **AWS:** versions that are already unlisted, archived, or deleted are skipped, so unlisted versions do not reappear in later runs.
- **GCP:** the repository format is read from Artifact Registry. Any other format (Docker, APT, YUM, KFP, Generic, Ruby) stops with an error naming the format. npm scopes (`@scope/name`) and Go module paths are URL-decoded, and Maven packages (`group:artifact`) become `group/artifact` in the purl. For a remote repository, only packages that have already been fetched through the cache are listed.
- **JFrog:** the repository type is read from `/api/repositories/<repository>`, with a trailing `-cache` removed from the name. Maven packages are found from `.pom` files, and NuGet symbol packages (`.symbols.nupkg`) are ignored.

## Requirements

- Python 3.15 or later and [uv](https://docs.astral.sh/uv/)
- An AWS CLI profile with credentials for an account that can call Continuum (`continuum:CreatePackageDecision`). This is required for every `--type`.
- For `--type aws`: permissions for `codeartifact:ListPackages`, `codeartifact:ListPackageVersions`, and `codeartifact:UpdatePackageVersionsStatus` (only needed if you answer yes to the unlist prompt). The profile must be in the account that owns the CodeArtifact domain.
- For `--type gcp`: [Application Default Credentials](https://cloud.google.com/docs/authentication/application-default-credentials) with read access to the repository (for example `roles/artifactregistry.reader`), and the Artifact Registry API enabled on the project.
- For `--type jfrog`: an Artifactory access token with read access to the repository.

## Setup

```bash
cd csc_scan_code_artifact
uv sync
```

For GCP, sign in with Application Default Credentials. `gcloud auth login` is not enough, because the Python client does not read it.

```bash
gcloud auth application-default login
gcloud auth application-default set-quota-project <project-id>
```

## Usage

```bash
uv run csc-scan-code-artifact --type <aws|gcp|jfrog> --repository <repository> --aws-profile <profile> [type-specific options]
```

| Option | Required | Default | Description |
|---|---|---|---|
| `--type` | Yes | | Repository to scan: `aws`, `gcp`, or `jfrog` (case-insensitive). Any other value exits without scanning. |
| `--repository` | Yes | | Repository name. |
| `--aws-profile` | Yes | | AWS CLI profile name. Used for the Continuum client, and for CodeArtifact when `--type aws`. |
| `--aws-region` | No | `us-east-1` | AWS region used for both the CodeArtifact and Continuum clients. |
| `--domain` | `aws` and `jfrog` | | CodeArtifact domain name (`aws`), or the Artifactory base URL, for example `https://example.jfrog.io` (`jfrog`). Not used for `gcp`. |
| `--jfrog-api-key` | `jfrog` | | Artifactory access token, sent as a Bearer token. |
| `--gcp-project` | `gcp` | | Google Cloud project ID. |
| `--gcp-location` | No | `us` | Artifact Registry location, for example `us` or `us-central1`. Must match where the repository lives. |

## Examples

AWS CodeArtifact:

```bash
uv run csc-scan-code-artifact --type aws --domain never-winter --repository npm-store --aws-profile never-winter
```

Google Artifact Registry:

```bash
uv run csc-scan-code-artifact --type gcp --repository npm-store --gcp-project my-project --gcp-location us-central1 --aws-profile never-winter
```

JFrog Artifactory:

```bash
uv run csc-scan-code-artifact --type jfrog --domain https://example.jfrog.io --repository pypi-remote --jfrog-api-key "$JFROG_API_KEY" --aws-profile never-winter
```

Output for AWS has this shape (values are illustrative):

```
Getting Code Artifact Package Versions...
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

For `gcp` and `jfrog` the last two lines are replaced by `Unlisting is not supported ... No versions were changed.`

## Known limitations

- Every version triggers one `CreatePackageDecision` call, so large repositories take a while.
- Versions are listed one package at a time (AWS and GCP), so the "Listing versions" phase is also slow on repositories with many packages. There is no output during the initial package listing.
- AWS scans only `Published` versions. Versions in other states (`Unfinished`, `Unlisted`, `Archived`, `Disposed`, `Deleted`) are not checked. GCP and JFrog have no such filter.
- Unlisting works only for AWS. Artifact Registry and Artifactory have no unlisted state, so for those the script only reports.
- The unlist prompt covers all reported versions at once. There is no way to select a subset or skip the prompt with a flag.
- `--jfrog-api-key` is passed on the command line, so it can appear in shell history and process listings. Prefer a short-lived, read-only token.

## Troubleshooting

- `ExpiredTokenException`: refresh your credentials (for example `aws sso login --profile <profile>`) and pass `--aws-profile`.
- `ResourceNotFoundException` on `ListPackageVersions`: check that `--domain` and `--repository` match the profile's account and region.
- `DefaultCredentialsError` (GCP): run `gcloud auth application-default login`. `gcloud auth login` does not create these credentials.
- `404 Requested entity was not found` (GCP): the repository does not exist at that project and location. Run `gcloud artifacts repositories list --project <project-id>` and pass the location it shows to `--gcp-location`.
- `403 ... API has not been used` (GCP): run `gcloud services enable artifactregistry.googleapis.com --project <project-id>`.
- `Unsupported repository format` (GCP) or `Unsupported package type` (JFrog): Continuum can only evaluate the formats listed under [Supported repositories](#supported-repositories).
- `For JFrog please add an API key`: pass `--jfrog-api-key`.

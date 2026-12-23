# github-org-to-ccv
Creates a Continuum for Code Vulnerabilities (CCV) environment for each repository in a GitHub organization.
## What it does
1. Reads your GitHub personal access token from the `GITHUB_TOKEN` environment variable, or prompts for it without echoing if the variable is not set.
2. Lists every repository in the organization given by `--github-org` (`orgs/<org>/repos`, following GitHub pagination, 100 per page).
3. Asks `Are you sure you want to onboard N repos? (y|n)`. Any answer other than `y` exits without creating environments.
4. Lists existing CCV environments and creates one for each repository that does not have one yet, showing a progress bar.
Each environment is named `<org>-<repo>` with `-` inside the org and repo names replaced by `_`. For example, `my-org/my-repo` becomes `my_org-my_repo`. Repositories whose environment name already exists are skipped.
Each new environment is created with:
| Setting | Value |
|---|---|
| Source | The repository, through the GitHub integration given by `--continuum-integration-id` |
| `scanFrequency` | `PT0H` |
| `patchCreationPolicy` | `ENABLED` if `--enable-patch-creation` is set, otherwise `DISABLED` |
| `focusMode` | `--scan-mode` (`FOCUSED` or `COMPREHENSIVE`) |
CCV calls use the `continuum` client in `us-east-1`.
## Requirements
- Python 3.15 or later and [uv](https://docs.astral.sh/uv/)
- A GitHub personal access token that can list the organization's repositories
- The ID of a GitHub integration already set up in CCV for that organization
- An AWS CLI profile with permission to list and create Continuum environments
## Setup
```bash
cd github_org_to_ccv
uv sync
```
## Usage
```bash
export GITHUB_TOKEN=<token>   # optional; you are prompted if it is not set
uv run github-org-to-ccv --github-org <org> --continuum-integration-id <id> [options]
```
| Option | Required | Default | Description |
|---|---|---|---|
| `--github-org` | Yes | | GitHub organization to onboard. |
| `--continuum-integration-id` | Yes | | CCV GitHub integration ID for the organization. |
| `--aws-profile` | No | `default` | AWS CLI profile with credentials for your CCV environment. |
| `--scan-mode` | No | `FOCUSED` | `FOCUSED` or `COMPREHENSIVE`. |
| `--enable-patch-creation` | No | `False` | Let CCV create pull requests with patches for findings. |
| `--max-issues-limit` | No | none | Maximum number of findings per scan. |
To onboard several organizations, run the script once per organization.
## Example
```bash
uv run github-org-to-ccv \
  --github-org my-org \
  --continuum-integration-id 1234abcd \
  --aws-profile my-ccv-profile \
  --scan-mode COMPREHENSIVE
```
Sample session with `GITHUB_TOKEN` unset:
```
GitHub personal access token:
Are you sure you want to onboard 12 repos? (y|n) y
Onboarding Repos: 100%|██████████| 12/12 [00:08<00:00,  1.45repo/s]
```

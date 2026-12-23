import requests
import argparse
import getpass
import os
from tabulate import tabulate
from tqdm import tqdm
import boto3
from typing import List, Literal, Dict, get_args

# 1. Initialize the parser
parser = argparse.ArgumentParser(
    description="Welcome! You are going to onboard all of your GitHub repos to Continuum for Code Vulnerabilities."
)

# 2. Add arguments
parser.add_argument(
    "--aws-profile",
    help="Your AWS CLI profile that has credentials to your CCV environment.",
    default="default",
    type=str
)
parser.add_argument(
    "--github-org",
    help="The GitHub Org you want to onboard",
    type=str,
    required=True
)
parser.add_argument(
    "--continuum-integration-id",
    help="The AWS Continuum Integration ID for your GitHub org.",
    type=str,
    required=True
)
parser.add_argument(
    "--enable-patch-creation",
    help="Would you like CCV to create patches in PR format for your findings?",
    type=bool,
    default=False
)
parser.add_argument(
    "--scan-mode",
    help="Which mode would you like to scan with, COMPREHENSIVE or FOCUSED.",
    default="FOCUSED",
    type=str,
    choices=get_args(Literal['COMPREHENSIVE', "FOCUSED"])
)
parser.add_argument(
    "--max-issues-limit",
    help="would you like to set a max limit on the number of findings found?",
    default=None,
    type=int
)

# 3. Parse the arguments
args = parser.parse_args()

# Read the token from the environment or a hidden prompt so it never lands in shell history.
GITHUB_PAT = os.environ.get("GITHUB_TOKEN") or getpass.getpass("GitHub personal access token: ")

BASE_API_URL = "https://api.github.com"


def _get(path: str, params: dict | None = None):
    headers = {
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {GITHUB_PAT}",
        "X-GitHub-Api-Version": "2026-03-10",
    }
    url = f"{BASE_API_URL}/{path}"
    params = {"per_page": 100, **(params or {})}  # 100 is the GitHub maximum

    results = None
    while url:
        response = requests.get(url, headers=headers, params=params)
        response.raise_for_status()
        data = response.json()

        if isinstance(data, list):
            results = (results or []) + data
        else:
            # Non-list response (single object): nothing to paginate.
            # Some endpoints wrap the list, e.g. {"total_count": n, "items": [...]}
            # and would need handling for that key.
            return data

        url = response.links.get("next", {}).get("url")
        params = None  # the "next" URL already includes the query string

    return results


def _get_all_repos_for_org(org: str):
    repos = _get(f'orgs/{org}/repos')
    return [{'name': repo['name'], 'full_name': repo['full_name'], 'environment_name': f"{org.replace('-', '_')}-{repo['name'].replace('-', '_')}"} for repo in repos]


def _get_current_environments(client: boto3.client):
    paginator = client.get_paginator('list_environments')
    return [env['name'] for page in paginator.paginate() for env in page['items']]


def _create_new_environment(client: boto3.client, env_name: str, repo_full_name: str):
    configuration = {
        'codeConfiguration': {
            'sourceConfiguration': {
                'repositorySources': [
                    {
                        'integrationId': args.continuum_integration_id,
                        'repository': repo_full_name,
                    },
                ]
            },
            'environmentConfiguration': {
                'scanFrequency': 'PT0H',
                'patchCreationPolicy': 'ENABLED' if args.enable_patch_creation else 'DISABLED',
                'focusMode': args.scan_mode
            }
        }
    }
    if args.max_issues_limit:
        configuration['codeConfiguration']['environmentConfiguration']['issueBudget'] = {'maxIssuesPerScan': args.max_issues_limit}
    client.create_environment(
        name=env_name,
        configuration=configuration
    )


def main() -> None:
    continuum_client = boto3.Session(profile_name=args.aws_profile).client('continuum', region_name='us-east-1')
    repos_to_onboard = []
    repos_to_onboard += _get_all_repos_for_org(args.github_org)
    confirmation = input(
        f"Are you sure you want to onboard {len(repos_to_onboard)} repos? (y|n) "
    )
    if confirmation.lower() != 'y':
        exit(0)
    current_envs = _get_current_environments(continuum_client)
    for repo in tqdm(repos_to_onboard, desc="Onboarding Repos", unit="repo"):
        if repo['environment_name'] not in current_envs:
            _create_new_environment(continuum_client, repo['environment_name'], repo['full_name'])

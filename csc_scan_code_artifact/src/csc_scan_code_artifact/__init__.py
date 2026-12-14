#!/usr/bin/env python3
"""List all packages and versions in an AWS CodeArtifact repository."""
import argparse
import json
from tabulate import tabulate
from typing import List, Dict
import boto3
from tqdm import tqdm


def list_packages(client: boto3.client, domain: str, repository: str) -> List[str]:
    kwargs = {"domain": domain, "repository": repository}

    paginator = client.get_paginator("list_packages")
    for page in paginator.paginate(**kwargs):
        yield from page["packages"]


def list_versions(client: boto3.client, domain: str, repository: str, package: str, fmt: str, namespace: str = None) -> List[str]:
    kwargs = {
        "domain": domain,
        "repository": repository,
        "package": package,
        "format": fmt,
    }
    if namespace:
        kwargs["namespace"] = namespace

    paginator = client.get_paginator("list_package_versions")
    for page in paginator.paginate(**kwargs):
        for v in page["versions"]:
            yield v["version"]


def _check_package_version(client: boto3.client, purl: str) -> Dict[str, str]:
    response = client.create_package_decision(purl=purl)
    return {
        "purl": purl,
        "decision": response['evaluatedAction'],
        "mode": response['enforcementMode'],
        "reason": response['reason']
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--domain", required=True)
    parser.add_argument("--repository", required=True)
    parser.add_argument(
        "--region", help="AWS region (defaults to your configured region)", default='us-east-1')
    parser.add_argument(
        "--profile", help="AWS profile name", default='default')
    args = parser.parse_args()

    session = boto3.Session(profile_name=args.profile, region_name=args.region)
    client = session.client("codeartifact")

    packages_to_check = []
    for pkg in list_packages(client, args.domain, args.repository):
        for ver in list_versions(
            client,
            args.domain,
            args.repository,
            pkg["package"],
            pkg["format"],
            pkg.get("namespace"),
        ):
            if pkg.get("namespace"):
                packages_to_check.append(f"pkg:{pkg['format']}/@{pkg['namespace']}/{pkg['package']}@{ver}")
            else:
                packages_to_check.append(f"pkg:{pkg['format']}/{pkg['package']}@{ver}")
    results = []
    continuum_client = session.client('continuum')
    print("Running Continuum Supply Chain Decision Matrix")
    for purl in tqdm(packages_to_check):
        eval_response = _check_package_version(continuum_client, purl)
        if eval_response['decision'] != 'ALLOW':
            results.append(eval_response)
    print(tabulate(results, headers='keys', tablefmt='grid'))

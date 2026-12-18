#!/usr/bin/env python3
"""List all packages and versions in an AWS CodeArtifact repository."""
import argparse
import json
import sys
from collections import defaultdict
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
        # Skip versions that are already unlisted, archived, or deleted.
        "status": "Published",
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


def _confirm(prompt: str) -> bool:
    """Ask a yes/no question on stdin. Anything other than yes is treated as no."""
    try:
        return input(prompt).strip().lower() in ("y", "yes")
    except EOFError:
        return False


def unlist_versions(client: boto3.client, domain: str, repository: str, blocked: List[Dict]) -> None:
    """Set the status of each blocked package version to Unlisted in CodeArtifact."""
    grouped = defaultdict(list)
    for item in blocked:
        grouped[(item["format"], item["namespace"], item["package"])].append(item["version"])

    for (fmt, namespace, package), versions in grouped.items():
        # update_package_versions_status accepts at most 100 versions per call.
        for i in range(0, len(versions), 100):
            kwargs = {
                "domain": domain,
                "repository": repository,
                "format": fmt,
                "package": package,
                "versions": versions[i:i + 100],
                "targetStatus": "Unlisted",
            }
            if namespace:
                kwargs["namespace"] = namespace
            response = client.update_package_versions_status(**kwargs)
            for ver, err in response.get("failedVersions", {}).items():
                print(f"Failed to unlist {package}@{ver}: {err.get('errorCode')} {err.get('errorMessage')}")
    print(f"Unlisted {len(blocked)} package version(s).")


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
    package_info = {}
    print("Getting Package Versions...")
    packages = list(list_packages(client, args.domain, args.repository))
    for pkg in tqdm(packages, desc="Listing versions", unit="pkg"):
        for ver in list_versions(
            client,
            args.domain,
            args.repository,
            pkg["package"],
            pkg["format"],
            pkg.get("namespace"),
        ):
            if pkg.get("namespace"):
                purl = f"pkg:{pkg['format']}/@{pkg['namespace']}/{pkg['package']}@{ver}"
            else:
                purl = f"pkg:{pkg['format']}/{pkg['package']}@{ver}"
            packages_to_check.append(purl)
            package_info[purl] = {
                "format": pkg["format"],
                "namespace": pkg.get("namespace"),
                "package": pkg["package"],
                "version": ver,
            }
    results = []
    continuum_client = session.client('continuum')
    print()
    print("Running Continuum Supply Chain Decision Matrix...")
    for purl in tqdm(packages_to_check, desc="Analyzing packages", unit="pkg"):
        eval_response = _check_package_version(continuum_client, purl)
        if eval_response['decision'] != 'ALLOW':
            results.append(eval_response)
    print(tabulate(results, headers='keys', tablefmt='grid'))

    if not results:
        return

    if not _confirm(f"Unlist these {len(results)} package version(s) in CodeArtifact? [y/N]: "):
        sys.exit(0)

    unlist_versions(client, args.domain, args.repository, [package_info[r["purl"]] for r in results])

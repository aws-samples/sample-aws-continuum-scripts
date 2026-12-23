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
from .artifact_registry import ArtifactRegistry
from .code_artifact import CodeArtifact
from .jfrog import Artifactory


def run_aws_code_artifact(code_artifact: CodeArtifact):
    print("Getting Code Artifact Package Versions...")
    packages = list(code_artifact.list_packages())
    packages_to_check = []
    package_info = {}
    for pkg in tqdm(packages, desc="Listing versions", unit="pkg"):
        for ver in code_artifact.list_versions(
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
    return packages_to_check, package_info


def run_jfrog_artifactory(jfrog_artifactory: Artifactory):
    print("Getting Code Artifact Package Versions...")
    packages = jfrog_artifactory.list_packages()
    packages_to_check = [jfrog_artifactory.to_purl(package[0], package[1], package[2]) for package in packages]
    package_info = [{"format": package[0], "package": package[1], "version": package[2]} for package in packages]
    
    return packages_to_check, package_info


def run_gcp_artifact_registry(artifact_registry: ArtifactRegistry):
    print("Getting Artifact Registry Package Versions...")
    packages = artifact_registry.list_packages()
    packages_to_check = [artifact_registry.to_purl(*package) for package in packages]
    package_info = [{"format": package[0], "package": package[1], "version": package[2]} for package in packages]
    return packages_to_check, package_info


def _check_package_version(continuum_client: boto3.client, purl: str) -> Dict[str, str]:
    response = continuum_client.create_package_decision(purl=purl)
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--type", required=True, help="What artifact repository are you scanning, AWS, GCP or JFrog?")
    parser.add_argument("--domain", help="CodeArtifact domain (AWS) or JFrog base URL (JFrog)")
    parser.add_argument("--repository", required=True)

    # AWS Specific Arguments
    parser.add_argument(
        "--aws-region", help="AWS region (defaults to your configured region)", default='us-east-1')
    parser.add_argument(
        "--aws-profile", help="AWS profile name", default='default', required=True)
    
    # JFrog Specific Arguments
    parser.add_argument(
        "--jfrog-api-key", help="API Key for JFrog", default=None
    )
    
    # GCP Specific Arguments
    parser.add_argument("--gcp-project", help="Google Cloud project ID")
    parser.add_argument(
        "--gcp-location", help="Artifact Registry location, for example us or us-central1", default='us')
    args = parser.parse_args()

    if args.type.lower() in ('aws', 'jfrog') and not args.domain:
        parser.error("--domain is required for AWS and JFrog.")
    if args.type.lower() == 'gcp' and not args.gcp_project:
        parser.error("--gcp-project is required for GCP.")

    if args.type.lower() == 'aws':
        code_artifact = CodeArtifact(args.aws_profile, args.aws_region, args.domain, args.repository)
        packages_to_check, package_info = run_aws_code_artifact(code_artifact)
    elif args.type.lower() == 'jfrog':
        if not args.jfrog_api_key:
            print("For JFrog please add an API key with `--jfrog-api-key` argument.")
            exit(0)
        jfrog_artifactory = Artifactory(args.domain, args.jfrog_api_key, args.repository)
        packages_to_check, package_info = run_jfrog_artifactory(jfrog_artifactory)
    elif args.type.lower() == 'gcp':
        artifact_registry = ArtifactRegistry(args.gcp_project, args.gcp_location, args.repository)
        packages_to_check, package_info = run_gcp_artifact_registry(artifact_registry)
    else:
        exit(0)

    
    results = []
    session = boto3.Session(profile_name=args.aws_profile, region_name=args.aws_region)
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

    if args.type.lower() == 'gcp':
        # Artifact Registry has no unlisted state, so there is nothing to offer.
        artifact_registry.unlist_versions([])
        return
    elif args.type.lower() == 'jfrog':
        # Artifactory has no unlisted state, so there is nothing to offer.
        jfrog_artifactory.unlist_versions([])
        return

    if not _confirm(f"Unlist these {len(results)} package version(s) in CodeArtifact? [y/N]: "):
        sys.exit(0)

    if args.type.lower() == 'aws':
        code_artifact.unlist_versions([package_info[r["purl"]] for r in results])

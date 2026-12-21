import argparse
import json
import sys
from collections import defaultdict
from tabulate import tabulate
from typing import List, Dict
import boto3
from tqdm import tqdm


class CodeArtifact:
    def __init__(self, aws_profile: str, aws_region: str, domain: str, repository: str):
        session = boto3.Session(profile_name=aws_profile, region_name=aws_region)
        self.client = session.client("codeartifact")
        self.domain = domain
        self.repository = repository

    def list_packages(self) -> List[str]:
        kwargs = {"domain": self.domain, "repository": self.repository}

        paginator = self.client.get_paginator("list_packages")
        for page in paginator.paginate(**kwargs):
            yield from page["packages"]


    def list_versions(self, package: str, fmt: str, namespace: str = None) -> List[str]:
        kwargs = {
            "domain": self.domain,
            "repository": self.repository,
            "package": package,
            "format": fmt,
            # Skip versions that are already unlisted, archived, or deleted.
            "status": "Published",
        }
        if namespace:
            kwargs["namespace"] = namespace

        paginator = self.client.get_paginator("list_package_versions")
        for page in paginator.paginate(**kwargs):
            for v in page["versions"]:
                yield v["version"]


    def unlist_versions(self, blocked: List[Dict]) -> None:
        """Set the status of each blocked package version to Unlisted in CodeArtifact."""
        grouped = defaultdict(list)
        for item in blocked:
            grouped[(item["format"], item["namespace"], item["package"])].append(item["version"])

        for (fmt, namespace, package), versions in grouped.items():
            # update_package_versions_status accepts at most 100 versions per call.
            for i in range(0, len(versions), 100):
                kwargs = {
                    "domain": self.domain,
                    "repository": self.repository,
                    "format": fmt,
                    "package": package,
                    "versions": versions[i:i + 100],
                    "targetStatus": "Unlisted",
                }
                if namespace:
                    kwargs["namespace"] = namespace
                response = self.client.update_package_versions_status(**kwargs)
                for ver, err in response.get("failedVersions", {}).items():
                    print(f"Failed to unlist {package}@{ver}: {err.get('errorCode')} {err.get('errorMessage')}")
        print(f"Unlisted {len(blocked)} package version(s).")
from typing import Dict, Iterator, List, Tuple
from urllib.parse import quote, unquote

from google.cloud import artifactregistry_v1
from tqdm import tqdm

# Artifact Registry repository format -> purl type. Formats without an entry
# (Docker, APT, YUM, KFP, Generic, Ruby) cannot be evaluated by Continuum.
PURL_TYPES = {
    artifactregistry_v1.Repository.Format.GO: "golang",
    artifactregistry_v1.Repository.Format.MAVEN: "maven",
    artifactregistry_v1.Repository.Format.NPM: "npm",
    artifactregistry_v1.Repository.Format.PYTHON: "pypi",
}


class ArtifactRegistry:
    """Reads package versions from a Google Artifact Registry repository.

    Authenticates with Application Default Credentials, for example after
    `gcloud auth application-default login`.
    """

    def __init__(self, project: str, location: str, repository: str):
        self.client = artifactregistry_v1.ArtifactRegistryClient()
        self.repository_path = self.client.repository_path(project, location, repository)

    def _purl_type(self) -> str:
        repo = self.client.get_repository(name=self.repository_path)
        try:
            return PURL_TYPES[repo.format_]
        except KeyError:
            raise ValueError(
                f"Unsupported repository format {repo.format_.name!r} for {self.repository_path!r}. "
                f"Supported formats: {', '.join(f.name for f in PURL_TYPES)}"
            ) from None

    @staticmethod
    def _last_segment(resource_name: str) -> str:
        # Package and version IDs are URL-encoded, so "/" inside them appears as %2F
        # and the final path segment is always the whole ID.
        return unquote(resource_name.rsplit("/", 1)[1])

    def list_packages(self) -> List[Tuple[str, str, str]]:
        """Return a sorted list of (type, package, version) tuples.

        type is the purl type (golang, maven, npm, pypi). npm packages keep their
        scope ("@angular/core") and Maven packages are named "group:artifact".
        """
        purl_type = self._purl_type()
        results = set()
        # Materialize the package list first so the progress bar has a total.
        packages = list(self.client.list_packages(parent=self.repository_path))
        for package in tqdm(packages, desc="Listing versions", unit="pkg"):
            package_name = self._last_segment(package.name)
            for version in self.client.list_versions(parent=package.name):
                results.add((purl_type, package_name, self._last_segment(version.name)))
        return sorted(results)

    def to_purl(self, pkg_type: str, package: str, version: str) -> str:
        """Build a purl from a (type, package, version) tuple from list_packages."""
        if pkg_type == "maven":
            package = package.replace(":", "/")
        return f"pkg:{pkg_type}/{quote(package, safe='/@')}@{quote(version, safe='')}"

    def unlist_versions(self, blocked: List[Dict]) -> None:
        """Artifact Registry has no unlisted state, so nothing is changed."""
        print("Unlisting is not supported for Google Artifact Registry. No versions were changed.")

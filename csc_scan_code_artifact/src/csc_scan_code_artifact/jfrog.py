import requests
import re
from urllib.parse import quote

# Artifactory packageType (lowercased) -> purl type
PURL_TYPES = {
    "cargo": "cargo", "gems": "gem", "go": "golang", "maven": "maven",
    "npm": "npm", "nuget": "nuget", "pypi": "pypi",
}

class Artifactory:

    def __init__(self, base_url: str, api_key: str, repository: str):
        self.base_url = base_url + '/artifactory'
        self.headers = {"accept": "application/json", "authorization": f"Bearer {api_key}"}
        self.repository = repository


    def _parse_pypi(self, uri):
        fn = uri.rsplit("/", 1)[1]
        if fn.endswith(".whl"):  # name-version-pytag-abi-plat.whl
            name, ver = fn.split("-")[:2]
        elif fn.endswith(".tar.gz"):  # name-version.tar.gz
            name, ver = fn[:-7].rsplit("-", 1)
        else:
            return None
        return name.lower().replace("_", "-"), ver

    def _parse_npm(self, uri):
        if not uri.endswith(".tgz"):
            return None
        name = uri.split("/-/")[0].lstrip("/")  # keeps @scope/name
        fn = uri.rsplit("/", 1)[1]
        return name, fn[len(name.split("/")[-1]) + 1:-4]

    def _parse_cargo(self, uri):  # .../<name>-<version>.crate
        m = re.fullmatch(r"(.+?)-(\d+\.\d+\.\d+.*)\.crate", uri.rsplit("/", 1)[1])
        return m.groups() if m else None

    def _parse_gem(self, uri):  # <name>-<version>[-<platform>].gem
        m = re.fullmatch(r"(.+?)-(\d+(?:\.[0-9A-Za-z]+)*)(?:-.+)?\.gem", uri.rsplit("/", 1)[1])
        return m.groups() if m else None

    def _parse_go(self, uri):  # /<module>/@v/<version>.zip (uppercase letters are stored as !lowercase)
        m = re.fullmatch(r"/?(.+)/@v/(.+)\.zip", uri)
        if not m:
            return None
        return re.sub(r"!([a-z])", lambda x: x.group(1).upper(), m.group(1)), m.group(2)

    def _parse_maven(self, uri):  # /<group path>/<artifact>/<version>/<artifact>-<version>.pom
        if not uri.endswith(".pom"):
            return None
        parts = uri.strip("/").split("/")
        if len(parts) < 4:
            return None
        return f"{'.'.join(parts[:-3])}:{parts[-3]}", parts[-2]

    def _parse_nuget(self, uri):  # <id>.<version>.nupkg
        fn = uri.rsplit("/", 1)[1]
        if fn.endswith(".symbols.nupkg"):
            return None
        m = re.fullmatch(r"(.+?)\.(\d+(?:\.\d+)*(?:-[0-9A-Za-z.-]+)?)(?:\+.*)?\.nupkg", fn)
        return m.groups() if m else None
    
    def _list_files(self):
        # Lists every file in the repo with one call
        r = requests.get(f"{self.base_url}/api/storage/{self.repository}?list&deep=1&listFolders=0", headers=self.headers)
        r.raise_for_status()
        return [f["uri"] for f in r.json()["files"]]

    def list_packages(self):
        """Return a sorted list of (type, package, version) tuples for an Artifactory repo.

        type is the purl type (cargo, gem, golang, maven, npm, nuget, pypi). npm packages keep
        their scope ("@angular/core") and Maven packages are named "group:artifact".
        """
        _PARSERS = {
            "pypi": self._parse_pypi, "npm": self._parse_npm, "cargo": self._parse_cargo,"gems": self._parse_gem, "go": self._parse_go, "maven": self._parse_maven, "nuget": self._parse_nuget,
        }

        r = requests.get(f"{self.base_url}/api/repositories/{self.repository.removesuffix('-cache')}", headers=self.headers)
        r.raise_for_status()
        pkg_type = r.json()["packageType"].lower()
        if pkg_type not in _PARSERS:
            raise ValueError(f"Unsupported package type {pkg_type!r} for repo {self.repository!r}")
        parse, purl_type = _PARSERS[pkg_type], PURL_TYPES[pkg_type]
        return sorted({(purl_type, *p) for uri in self._list_files() if (p := parse(uri))})

    def to_purl(self, pkg_type, package, version):
        """Build a purl from a (type, package, version) tuple from list_packages.

                                                                        22.3.4.
        """
        t = PURL_TYPES.get(pkg_type.lower(), pkg_type.lower())
        if t == "maven":
            package = package.replace(":", "/")
        return f"pkg:{t}/{quote(package, safe='/@')}@{quote(version, safe='')}"

    def unlist_versions(self, blocked: List[Dict]) -> None:
        """Artifactory has no unlisted state, so nothing is changed."""
        print("Unlisting is not supported for JFrog Artifactory. No versions were changed.")

# Third-party notices

This file records direct Python dependencies declared in the repository.
It is not a complete software bill of materials (SBOM), and it does not
replace review of the exact resolved versions and transitive dependencies.

| Package | Declared requirement | Used for | License / upstream |
|---|---|---|---|
| Flask | `flask>=3.0,<4` | Web application framework | See [Flask license](https://github.com/pallets/flask/blob/main/LICENSE.txt) |
| openpyxl | `openpyxl>=3.1,<4` | XLSX export | See [openpyxl license](https://github.com/ericgazoni/openpyxl/blob/master/LICENCE) |

The project requirements files specify version ranges rather than exact
versions. Before making a release, inspect the resolved environment, include
transitive dependencies, and confirm the applicable license texts for the
versions actually shipped or installed.

No third-party package listed here is relicensed by the repository's MIT
license. Each dependency remains subject to its own license and notices.

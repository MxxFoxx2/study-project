# Licensing

This file defines the scope of the repository's root [MIT License](LICENSE).
The presence of that file does **not** mean that every file in this repository
is MIT-licensed.

## Covered by the MIT License

The MIT License applies only to original software source code authored by
Study Project contributors, and only where the file does not contain or
reproduce excluded third-party or methodology content:

- Python application and utility source authored for this project, including
  `run_web.py`, `validate_all.py`, and original Python modules under
  `webapp/` and `survey_engine/`;
- this coverage explicitly excludes the methodology-content directory and
  any source file or section that reproduces third-party material, test
  questions, instructions, answer keys, scoring keys, or other protected content.

If ownership or provenance of a particular file is unclear, do not assume it
is covered by MIT. Ask the maintainers and document the result before reuse.

## Not covered by the MIT License

Unless a separate written permission or license is recorded for the specific
material, the following are **not** licensed by the root MIT License:

- files in `Методика/` and `Материалы/`;
- `survey_engine/methodology_blocks/` and any other embedded test questions,
  test instructions, answer keys, scoring rules, interpretations, or
  reproductions of psychological instruments;
- educational-institution documents, assignments, practice materials, and
  technical specifications;
- third-party code, libraries, fonts, images, icons, datasets, and other assets;
- personal data, survey responses, generated reports, local databases, secrets,
  and other user-generated or operational data;
- documentation or presentation material that includes any of the above.

See [METHODOLOGY-MATERIALS-NOTICE.md](METHODOLOGY-MATERIALS-NOTICE.md) for the
current status of methodology and educational materials: their provenance and
redistribution permissions have not been established. No open license is
granted for those materials by this repository. This is a status notice, not
a claim that redistribution is necessarily prohibited or that the project
maintainers own the materials.

No Creative Commons license is applied to the documentation at this time.
A separate documentation license may be added only after the authorship and
third-party content of the relevant documents have been reviewed.

## Third-party software

Direct Python dependencies currently declared by the project are listed in
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md). Their own licenses remain
applicable. The dependency ranges are not a lockfile; the exact installed
versions and transitive dependencies must be checked for each release.

## Contributions

By submitting an original code contribution, you agree that the contribution
may be distributed under the MIT License within the scope defined above.
Do not submit material unless you have the right to contribute it under these
terms. Contributions containing third-party or methodology content require
separate review and must not be treated as MIT-licensed by default.

## Questions or uncertain files

When in doubt, treat a file as **not covered** until its provenance and
redistribution rights have been confirmed. See
[docs/PUBLICATION_CHECKLIST.md](docs/PUBLICATION_CHECKLIST.md).

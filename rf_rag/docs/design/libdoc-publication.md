# Proposal for the Robot Framework Foundation: publish a Libdoc per release

**Discussion draft**, not an existing requirement. A test author or LLM needs the
actual keyword names, documentation and signatures for the version it can use.
A documentation site showing only the latest release cannot answer that question.

Suggested practice for maintainers:

1. Generate a JSON Libdoc from the **installed release** in a clean CI environment.
   For example: `python -m robot.libdoc -s RAW MyLibrary MyLibrary-1.2.3.json`.
   Use the documented RF import name, not a guessed PyPI name.
2. Check for a nonempty keyword list and the expected library name and version.
   Review the export for private paths, credentials, examples and defaults before publishing.
3. Publish one immutable file per library and version alongside the GitHub/GitLab
   release, or ship it as package data in the wheel. No need to commit generated files
   to the main branch. A stable version-specific URL is more useful than a moving
   `latest` link. Keep historical versions accessible.
4. Optionally publish a small index mapping distribution, distribution version,
   RF import name, library version, generating RF version, artifact URL and SHA-256.
   If a distribution contains several libraries, publish one document per import.
   Document any initialization arguments or optional dependencies used in CI.

Consumers can reuse the documentation without executing packages. This complements
Libdoc itself; it does not require a new Robot Framework runtime dependency or
a central copy of every library in RF-RAG.

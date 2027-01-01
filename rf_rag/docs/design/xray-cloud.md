# Xray Cloud: read-only test import — design, not an enabled integration

**Goal.** A user selects a Jira project or a set of test keys, sees the Gherkin
scenarios, and finds the most relevant existing RF keywords for a step. Keep
the original Test key and source revision next to each suggestion. A suggestion
is not an existing binding. RF-RAG does not create Jira issues, change tests,
run executions or submit results. The orchestrator can consume the evidence.

## What already exists

- A local .feature file can already be explored. The current reader
  (`analysis/features.py`) detects a subset of EN/FR/DE scenarios and steps.
  It is not a full Gherkin parser: do not rely on it for Background, Examples,
  Rules, tags, multiline arguments or Xray traceability. Treat the current
  project import as a preview, not a synchronization protocol.
- To try an offline workflow, first export selected Cucumber tests from Xray
  as a ZIP and inspect the contents. Import a local folder containing only
  the reviewed .feature files as a project. No Xray credential is needed in
  RF-RAG. A ZIP alone is not reliable proof of a Test ID or its revision.
- The reviewed **private** client, xray_cloud_for_jira 0.13.0, already offers
  `get_tests`, explicit selection, paging, `modified_since`, throttling and
  retry handling. The default TEST selection includes steps but **omits
  gherkin**. EXPANDED_TEST asks for more than is required and includes
  versionId, which is not in the public Test schema reviewed here.
  Do not vendor the client, the migration utility, a wheel, or customer data.
  Confirm the actual deployed wheel and its source revision before integration.
  The client may stop at a 10,000-result window; check completeness explicitly.

## Option A — portable source, no network on the RF-RAG server

Use a separate, optional read-only collector in a trusted environment. Reuse
the existing Xray client there, not a second retry implementation in RF-RAG.
A small adapter needs only the public client method below. Keep the official
Xray API key and region configuration in the collector; never put tokens
in browser storage, rf-rag.toml, snapshots, logs or LLM evidence. Validate
the actual account and effective permissions in a test tenant. In particular,
a service account that worked before an app migration may no longer work.
Jira access alone is not proof of Xray API access.

Suggested minimal query, subject to a schema probe in the target region:

```python
fields = """
issueId projectId lastModified
testType { name kind }
scenarioType gherkin
jira(fields: ["key", "summary", "updated"])
"""
page = client.get_tests(project_id=project_id, limit=100, start=0,
                        all_pages=False, selection=fields)
```

- Target a project ID or batches of known issue IDs. Avoid a broad JQL search:
  Xray can reject JQL resolving to over 100 issues. Page by the number returned.
  Check GraphQL errors even on HTTP 200. If available, use a server-side type
  filter verified in that tenant. Do not equate an empty Gherkin value with
  permission to delete or overwrite a known test.
- Begin with Gherkin tests only. Report manual, generic and inaccessible tests
  separately. Do not acquire credentials in a web form. Exclude attachments,
  executions, datasets, user information and unrelated Jira fields. Preserve
  explicit language, scenario outlines and placeholders without expanding
  data; flag unavailable prerequisites. Scope access to approved projects.
- Use an official Gherkin parser in the optional adapter. Some Xray content
  is a scenario fragment rather than a full Feature. Preserve the raw text
  for inspection and create a synthetic wrapper only for parsing if needed.
  Keep a source map to the original lines; never invent missing steps.
- Export a versioned, bounded, non-executable JSON manifest with a source
  identifier, project ID, scan time, completeness, and the minimal records
  above. Store only an opaque tenant identifier. Use (tenant, issueId) as
  the stable key, the ticket key for display and a content hash for revision
  detection. Preserve a server-side version ID only if supported and returned.
  Validate all records and show an import preview before a project-level commit.
  Do not send unrestricted Jira content to external models.

## Option B — incremental synchronization, after the portable contract

- Save progress per tenant and project after a validated page. Throttle reads,
  respect Retry-After, back off on temporary transport failures/429/502/503/504
  and stop on permission errors. Never retry a mutation: none is needed here.
  Reuse the migration tool's lessons on resumability and partial results, not
  its copy logic, write verification or bulk concurrency settings.
- Page with a stable scope and deduplicate by stable ID. A changed total,
  duplicate, incomplete page, unsupported window, interrupted request or
  missing permission must not result in mass deletion. Keep the last complete
  snapshot until successful reconciliation. Only advance a high-water mark
  after commit; re-read an overlap using modifiedSince if supported. Periodic
  full reconciliation is required for removals and changed permissions.
- Keep Xray tests separate from RF suites. Link a scenario to an implemented
  test only through an explicit mapping or verified identifier. For each
  step, propose candidates with keyword, source, arguments, library version
  and dependency evidence. Do not infer coverage from textual proximity.
- Start with a read-only pilot on a small project. Test pagination over 100
  items, identical keys in different tenants, a renamed test, changed Gherkin
  without a changed summary, a French outline, Unicode, missing/forbidden
  fields, 429 with Retry-After, interruption and replay, and a partial scan
  that must not remove existing results. Verify no secrets or attachment
  contents leave the collector. No live Xray API was accessed for this study.

## Public contracts to verify before implementation

- [Xray Cloud GraphQL getTests](https://xray.cloud.getxray.app/doc/graphql/gettests.doc.html)
- [Xray Cloud GraphQL Test](https://eu.xray.cloud.getxray.app/doc/graphql/test.doc.html)
- [Xray Cloud REST v2 Cucumber export](https://docs.getxray.app/space/XRAYCLOUD/44577687/Exporting%2BCucumber%2BTests%2B-%2BREST%2Bv2)

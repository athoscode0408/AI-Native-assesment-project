# AI-Native Workflow Note

## Tools used

- ChatGPT for requirements decomposition, data-model expansion, permission-matrix review, API edge cases, documentation, and test generation
- AI-assisted implementation for repetitive Flask routes, SQLite queries, frontend API wiring, and UI scaffolding
- Local Python execution, JavaScript syntax checks, and `pytest` for verification

## Where AI materially accelerated the work

### Scope decomposition

AI helped separate five optional-looking capabilities into bounded implementations: presence indicators, comments/suggestions, version history, exports, and expanded roles. This prevented “real-time collaboration” from silently turning into an unfinishable CRDT project.

### Cross-surface consistency

The same permission rules had to be reflected in database constraints, backend checks, UI controls, reviewer documentation, and tests. AI accelerated the repetitive wiring while the final access semantics remained an engineering decision.

### Test coverage

AI helped enumerate tests with meaningful behavior rather than UI-only assertions: commenter-versus-viewer access, accepted suggestions updating document content, version restoration, active-presence reporting, and real PDF/Markdown output.

## AI-generated output changed or rejected

- Rejected full WebSocket/CRDT co-editing as disproportionate to the assessment scope.
- Replaced a proposed “fake online badge” with expiring server-backed tab heartbeats.
- Kept authorization checks on the server instead of trusting disabled UI controls.
- Added migration logic so existing databases continue working after introducing the commenter role.
- Limited automatic suggestion acceptance to safe text-node replacement and return a conflict when the document changed.
- Chose complete version snapshots for reliability over premature diff compression.
- Used a deterministic PDF library instead of requiring a browser executable or paid conversion API.
- Added `tinycss2` explicitly after dependency verification exposed that Bleach CSS sanitization requires it in the runtime environment.

## Verification approach

- Compiled the Python module with `py_compile`.
- Checked frontend JavaScript syntax with `node --check`.
- Ran eight automated tests against isolated temporary SQLite databases.
- Verified that PDF downloads begin with a valid `%PDF` signature.
- Verified Markdown export content and media type.
- Tested owner, editor, commenter, and viewer authorization paths.
- Verified accepted suggestions generate new document history.
- Verified version restore returns prior content.
- Verified active presence can report multiple users.
- Retained sanitization tests for script tags and unsafe URLs.

## Judgment retained by the engineer

AI accelerated implementation, but did not decide the product boundary. The engineer selected the permission semantics, accepted limitations, conflict behavior, persistence strategy, security boundaries, and what could honestly be described as “real-time.”

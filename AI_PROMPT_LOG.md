# Representative AI Prompt Log

This is a concise record of the AI decomposition and iteration strategy. It documents how AI accelerated work without treating generated output as authoritative.

## 1. Extension planning

**Prompt**

> Extend the existing timeboxed editor with active-user indicators, comments or suggestion mode, version history, Markdown/PDF export, and permissions beyond owner/editor/viewer. Preserve existing data and avoid claiming full real-time co-editing.

**Resulting decision**

- Add server-backed presence heartbeats
- Add both comments and text suggestions
- Add full revision snapshots
- Add commenter as an intermediate role
- Keep simultaneous text merging explicitly out of scope

## 2. Permission matrix review

**Prompt**

> Define a practical four-level document permission matrix and enumerate every protected operation. Keep sharing management owner-only and separate commenting from direct editing.

**Resulting decision**

- Viewer: read and export
- Commenter: viewer plus comments and suggestions
- Editor: direct edit, resolve/review, restore
- Owner: editor plus sharing and deletion

## 3. Database migration strategy

**Prompt**

> Add commenter to a SQLite table whose existing CHECK constraint only allows viewer/editor. Preserve current documents and shares without requiring users to delete the database.

**Resulting decision**

- Detect the old table definition
- Rebuild the share table with the expanded constraint
- Copy existing rows and restore foreign keys
- Backfill an initial version for documents without history

## 4. Honest real-time scope

**Prompt**

> What is the smallest working implementation of “real-time collaboration indicators” that is useful, testable, and honest within this architecture?

**Resulting decision**

- Per-tab heartbeat rows
- Short TTL and stale cleanup
- Poll active collaborators every few seconds
- Do not call it simultaneous editing, CRDT, or cursor synchronization

## 5. Suggestion safety review

**Prompt**

> Design suggestion acceptance for sanitized rich text without corrupting markup. Prefer a safe failure over an unsafe partial replacement.

**Resulting decision**

- Store selected original and proposed replacement as plain text
- Replace only a matching single text node
- Return a conflict if text changed or spans incompatible formatted nodes
- Create a new revision after acceptance

## 6. Export tradeoff review

**Prompt**

> Choose no-cost dependencies for Markdown and PDF export that work locally and in a simple Docker deployment. Avoid requiring a browser executable.

**Resulting decision**

- `markdownify` for Markdown
- ReportLab for deterministic PDF generation
- Basic structural fidelity rather than pixel-perfect browser rendering

## 7. Test prioritization

**Prompt**

> Expand the existing four tests with the strongest evidence for collaboration, history, permissions, presence, and export. Avoid superficial tests.

**Selected tests**

- Owner create/reopen
- Editor, commenter, and viewer permission boundaries
- Suggestion acceptance plus revision creation
- Version restoration
- Multi-user presence reporting
- Real Markdown and PDF downloads
- HTML sanitization
- Markdown import

## 8. Final evaluator review

**Prompt**

> Find any documentation claims stronger than the implementation and make limitations explicit while keeping the reviewer flow fast.

**Resulting changes**

- Described presence as near-real-time polling
- Documented text-node limitation for suggestions
- Clarified PDF/DOCX fidelity
- Added exact four-user reviewer flow
- Updated architecture, AI workflow, execution log, and walkthrough script

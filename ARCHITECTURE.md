# Architecture Note

## Product slice

The implementation now supports a coherent collaborative workflow:

1. Choose a simulated user.
2. Create or import a document.
3. Edit and autosave formatted content.
4. Share it as viewer, commenter, or editor.
5. Observe active collaborators in separate tabs.
6. Discuss work through comments and text suggestions.
7. Review or restore automatic revisions.
8. Export a portable Markdown or PDF copy.

The design adds meaningful collaboration without claiming full Google Docs-style concurrent editing.

## System shape

```text
Browser application
- contenteditable rich-text editor
- autosave and collaboration panel
- polling/heartbeat presence
- comments, suggestions, history, exports
                |
                | JSON, multipart, file downloads
                v
Flask API
- authorization and validation
- HTML sanitization
- import/export conversion
- suggestion application
                |
                | parameterized SQL
                v
SQLite
- users, documents, shares
- document_versions
- comments, suggestions
- presence
```

## Key decisions

### One deployable Flask service

A single service keeps local review and deployment fast. Vanilla JavaScript avoids a build pipeline while still demonstrating complete frontend/backend interaction.

### Browser-native rich text

The editor uses `contenteditable` and a deliberately small formatting surface. This is suitable for an assessment but not the long-term editor architecture. Production should use a schema-driven editor framework with stable selection anchors and collaboration plugins.

### Sanitized HTML persistence

Rich-text HTML is persisted so formatting survives refresh. Bleach sanitizes tags, attributes, protocols, and CSS on every write path, including imports and accepted suggestions.

### Four-level access model

- **Owner:** full document control, sharing, and deletion
- **Editor:** edit, comment, review suggestions, and restore versions
- **Commenter:** read, comment, and propose text changes
- **Viewer:** read and export only

The backend derives access from document ownership and persisted share records. UI state is never trusted as the authorization source.

### Presence without pretending to solve co-editing

Each open browser tab sends a heartbeat identified by document, user, and tab session. Stale rows expire after approximately 25 seconds. This provides useful collaboration awareness while avoiding a misleading partial CRDT implementation.

### Comments and suggestions as separate concepts

Comments may be general or include selected text as context. Suggestions store original and replacement text. Owners and editors may accept or reject pending suggestions. Acceptance creates a new document revision.

### Automatic version snapshots

Every successful content-changing save stores a complete snapshot. Full snapshots are intentionally simple and reliable for this scale. A production system could use deduplication, deltas, retention policies, and named checkpoints.

### Local export

Markdown export uses HTML-to-Markdown conversion. PDF export uses ReportLab and preserves document structure at a basic level without requiring a paid service or headless-browser dependency.

## Data model

```text
users
- id
- name
- email

documents
- id
- owner_id
- title
- content_html
- created_at
- updated_at

shares
- document_id
- user_id
- permission: viewer | commenter | editor

document_versions
- document_id
- version_number
- title
- content_html
- created_by
- reason
- created_at

comments
- document_id
- author_id
- body
- quoted_text
- status: open | resolved
- resolution metadata

suggestions
- document_id
- author_id
- original_text
- suggested_text
- status: pending | accepted | rejected
- resolution metadata

presence
- document_id
- user_id
- session_id
- last_seen
```

## Reliability and validation

- SQLite foreign keys enabled per connection
- Automatic migration of the earlier viewer/editor share constraint to include commenter
- Parameterized SQL throughout
- 120-character normalized titles
- 2 MB upload limit and extension allowlist
- Server-side HTML sanitization
- Permission checks for every protected operation
- Expiring presence records
- Revision created after accepted suggestions and saves
- Conflict response when suggested source text can no longer be located safely
- API errors surfaced through visible toast messages
- Health endpoint at `/health`
- Eight isolated API tests using temporary databases

## Deliberate limitations

- No simultaneous keystroke merging, remote cursors, CRDT, or operational transformation
- Presence uses polling rather than WebSockets
- Comments use quoted text rather than durable editor-position anchors
- Suggestions apply only when the original text exists in one text node
- Full snapshots can grow quickly for large or frequently edited documents
- PDF export prioritizes readable structure over pixel-perfect editor fidelity
- Seeded users replace production authentication and invitation delivery
- DOCX import is intentionally lossy for advanced styles, tables, and images

## Next production steps

1. Adopt TipTap/ProseMirror or Lexical with a structured document schema.
2. Add revision identifiers and optimistic concurrency control.
3. Move presence and document events to WebSockets.
4. Store comment anchors against editor positions rather than copied text.
5. Use Postgres with formal migrations and background cleanup jobs.
6. Add authenticated sessions, CSRF protection, audit logs, and invitation workflows.
7. Add Playwright multi-tab collaboration tests.

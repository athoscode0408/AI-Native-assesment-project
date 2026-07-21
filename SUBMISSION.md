# Submission Contents

## Included

- `app.py` — Flask API, SQLite persistence, access control, collaboration, history, import, and export logic
- `templates/index.html` — application shell, dialogs, toolbar, collaboration panel, and permission UI
- `static/app.js` — editor, autosave, presence, comments, suggestions, history, exports, sharing, and user switching
- `static/styles.css` — responsive editor and collaboration interface
- `tests/test_app.py` — eight automated API tests
- `pytest.ini` — stable local test discovery
- `README.md` — setup, reviewer flow, permissions, limitations, and deployment instructions
- `ARCHITECTURE.md` — architecture, data model, tradeoffs, and production next steps
- `AI_WORKFLOW.md` — AI use, rejected output, changes, and verification
- `WALKTHROUGH_SCRIPT.md` — 3–5 minute video outline
- `walkthrough-url.txt` — placeholder for the final Loom or YouTube URL
- `Dockerfile` and `.dockerignore` — containerized run path
- `render.yaml` — Render deployment blueprint
- `sample-import.md` — import demonstration asset

## Live product URL

`ADD_AFTER_DEPLOYMENT`

The source is deployment-ready, but this package does not contain a hosted third-party URL. Deploy using the included Render blueprint and replace the placeholder.

## Walkthrough video URL

See `walkthrough-url.txt` and replace its placeholder after recording.

## Demo accounts

No passwords are required:

- `avery@ajaia.test` — owner demo
- `blake@ajaia.test` — editor demo
- `casey@ajaia.test` — viewer demo
- `drew@ajaia.test` — commenter demo

## Working

- Document creation, rename, editing, autosave, reopen, and delete
- Rich-text formatting
- TXT, Markdown, and DOCX import
- Owner/editor/commenter/viewer access behavior
- Active-user presence indicators across browser tabs
- Comments on selections and general comments
- Suggested replacements with accept/reject workflow
- Version history and restore
- Markdown and PDF export
- SQLite persistence and backward-compatible share-role migration
- Validation, sanitization, API errors, Docker setup, and eight passing tests

## Known limitations

- Presence is near-real-time polling, not simultaneous text merging
- No remote cursors or CRDT conflict resolution
- Suggestion acceptance requires selected text to remain in one text node
- Seeded users are a review shortcut rather than production authentication
- PDF and DOCX conversion prioritize practical behavior over complete visual fidelity

## Next production steps

- Structured editor framework and durable comment anchors
- Optimistic concurrency plus WebSocket collaboration
- Managed Postgres and formal migrations
- Real authentication, invitations, and audit trails
- Playwright multi-tab end-to-end tests

# Ajaia Docs

A lightweight collaborative document editor built for the Ajaia AI-Native Full Stack Developer assessment.

## What works

- Create, rename, edit, autosave, reopen, and delete documents
- Rich-text formatting: bold, italic, underline, headings, bulleted lists, and numbered lists
- Import `.txt`, `.md`, and `.docx` files as editable documents, up to 2 MB
- Four-level access model: owner, editor, commenter, and viewer
- Visible owned/shared document distinction
- Active-collaborator presence indicators using browser heartbeats
- General comments and comments attached to selected text
- Suggested text replacements with owner/editor accept or reject actions
- Automatic document version history with restore support
- Export to Markdown and PDF
- SQLite persistence across refreshes and application restarts
- Server-side permission enforcement, validation, and HTML sanitization
- Responsive browser UI
- Eight automated tests covering core and collaboration flows

## Demo users

No password is required for this scoped assessment. Switch users from the top-right selector.

| User | Email | Suggested demo role |
|---|---|---|
| Avery Owner | `avery@ajaia.test` | Owner |
| Blake Collaborator | `blake@ajaia.test` | Editor |
| Casey Reviewer | `casey@ajaia.test` | Viewer |
| Drew Commenter | `drew@ajaia.test` | Commenter |

## Local setup

### Option 1: Python

Prerequisite: Python 3.11 or newer.

```bash
python -m venv .venv

# macOS/Linux
source .venv/bin/activate

# Windows PowerShell
.venv\Scripts\Activate.ps1

python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python app.py
```

Open `http://localhost:5000`.

On Windows, use `python -m pip` rather than plain `pip` so dependencies are installed into the same Python environment that runs the app.

### Option 2: Docker

```bash
docker build -t ajaia-docs .
docker run --rm -p 5000:5000 -v ajaia-data:/app/data ajaia-docs
```

Open `http://localhost:5000`.

## Run tests

```bash
python -m pytest -q
```

Expected result:

```text
8 passed
```

## Quick reviewer flow

1. Act as **Avery Owner** and create a document.
2. Add formatted content and wait for **Saved**.
3. Open **Share** and assign:
   - Blake as editor
   - Casey as viewer
   - Drew as commenter
4. Open the application in another browser tab and switch to Blake or Drew. The first tab displays an active-collaborator indicator.
5. As Drew, select document text and create a comment and a suggested replacement.
6. As Avery, resolve the comment and accept or reject the suggestion.
7. Open **History** and restore an earlier version.
8. Use **Export** to download Markdown and PDF copies.
9. Switch to Casey and confirm the document is read-only while export remains available.
10. Import `sample-import.md` and confirm that it opens as editable rich text.

## Permission model

| Role | Read/export | Comment/suggest | Edit/restore | Share/delete |
|---|---:|---:|---:|---:|
| Viewer | Yes | No | No | No |
| Commenter | Yes | Yes | No | No |
| Editor | Yes | Yes | Yes | No |
| Owner | Yes | Yes | Yes | Yes |

Permissions are checked by the API. Disabling buttons in the browser is only a usability measure, not the authorization boundary.

## Collaboration notes

Presence is implemented with an 8-second client heartbeat and short server-side expiry. It shows who is currently viewing a document, but it is not a CRDT or operational-transformation implementation. Simultaneous keystroke merging and remote cursors are intentionally outside this assessment build.

Suggestions operate on selected plain text. Accepting a suggestion replaces the first matching text node. If the document changed or the selection spans multiple formatted nodes, automatic acceptance may return a conflict message rather than risk corrupting rich-text markup.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `DATABASE_PATH` | `./data/ajaia_docs.db` | SQLite database location |
| `PORT` | `5000` | HTTP port |
| `FLASK_DEBUG` | unset | Set to `1` for local debug mode |

## Deployment

A `render.yaml` and `Dockerfile` are included.

For Render:

1. Push this folder to a Git repository.
2. Create a new Blueprint in Render and select the repository.
3. Deploy the generated web service.
4. Use the assigned public URL as the live product URL.

The included Render configuration uses a local SQLite file. On hosts with ephemeral filesystems, data can reset during redeploys or instance replacement. A production deployment should use managed Postgres, formal migrations, authenticated sessions, and durable object storage.

## Production-oriented next steps

- Replace `contenteditable` and `execCommand` with TipTap, Lexical, or ProseMirror
- Add optimistic concurrency tokens before supporting simultaneous editing
- Replace polling presence with WebSockets or server-sent events
- Add threaded comments with stable document anchors
- Add end-to-end Playwright coverage
- Move persistence to Postgres and add a migration framework

See [ARCHITECTURE.md](ARCHITECTURE.md), [AI_WORKFLOW.md](AI_WORKFLOW.md), and [SUBMISSION.md](SUBMISSION.md).

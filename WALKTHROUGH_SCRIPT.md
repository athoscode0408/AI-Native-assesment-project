# 3–5 Minute Walkthrough Script

## 0:00–0:25 — Product and scope

“This is Ajaia Docs, a focused collaborative document editor. It supports the required create-edit-import-share workflow plus practical collaboration features, without claiming full Google Docs-style concurrent text merging.”

## 0:25–1:05 — Editing and persistence

- Act as Avery Owner.
- Create and rename a document.
- Add a heading, formatted text, and a list.
- Point out autosave.
- Refresh and reopen the document.

## 1:05–1:35 — File handling and export

- Import `sample-import.md`.
- Show that headings and lists become editable rich text.
- Export the document as Markdown and PDF.
- Mention the 2 MB upload limit and supported file types.

## 1:35–2:20 — Sharing and permissions

- Share with Blake as editor, Casey as viewer, and Drew as commenter.
- Explain the four-level permission matrix.
- Switch to Casey and show read-only behavior.
- Switch to Drew and show that editing is disabled while comments and suggestions remain available.

## 2:20–3:10 — Collaboration

- Open a second browser tab with a different user and show the active-user indicator.
- Select text as Drew and add a contextual comment.
- Create a suggested replacement.
- Return to Avery and resolve the comment, then accept or reject the suggestion.

## 3:10–3:40 — Version history

- Open the History tab.
- Explain that every successful content-changing save creates a snapshot.
- Restore an earlier version and point out that the current state remains in history.

## 3:40–4:25 — Engineering and AI decisions

- One Flask deployment and SQLite for quick reviewability.
- Server-side permission enforcement and sanitized HTML.
- AI accelerated requirements decomposition, repetitive wiring, and test enumeration.
- Rejected a rushed CRDT implementation; used honest expiring presence heartbeats instead.
- Added safe conflict behavior for suggestions that can no longer be applied.

## 4:25–5:00 — Verification and next steps

- Mention eight passing automated tests.
- Explain key limitations: polling presence, no remote cursors, and simple suggestion anchors.
- Next: TipTap/ProseMirror, optimistic concurrency, WebSockets, Postgres, authentication, and Playwright multi-tab tests.

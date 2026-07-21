from __future__ import annotations

import html
import io
import os
import re
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import bleach
import markdown
from bleach.css_sanitizer import CSSSanitizer
from bs4 import BeautifulSoup, NavigableString
from docx import Document as DocxDocument
from flask import Flask, jsonify, render_template, request, send_file
from markdownify import markdownify as html_to_markdown
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer
from werkzeug.exceptions import RequestEntityTooLarge
from werkzeug.utils import secure_filename

ALLOWED_EXTENSIONS = {"txt", "md", "docx"}
MAX_UPLOAD_BYTES = 2 * 1024 * 1024
SHARE_PERMISSIONS = {"viewer", "commenter", "editor"}
COMMENT_PERMISSIONS = {"owner", "editor", "commenter"}
EDIT_PERMISSIONS = {"owner", "editor"}
PRESENCE_TTL_SECONDS = 25

ALLOWED_TAGS = [
    "p", "br", "strong", "b", "em", "i", "u", "s", "h1", "h2", "h3",
    "ul", "ol", "li", "blockquote", "pre", "code", "a", "span", "div"
]
ALLOWED_ATTRIBUTES = {
    "a": ["href", "title", "target", "rel"],
    "span": ["style"],
    "div": ["style"],
    "p": ["style"],
}
ALLOWED_STYLES = ["font-size", "text-align"]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sanitize_html(value: str) -> str:
    css_sanitizer = CSSSanitizer(allowed_css_properties=ALLOWED_STYLES)
    return bleach.clean(
        value or "",
        tags=ALLOWED_TAGS,
        attributes=ALLOWED_ATTRIBUTES,
        protocols=["http", "https", "mailto"],
        css_sanitizer=css_sanitizer,
        strip=True,
    )


def get_db(app: Flask) -> sqlite3.Connection:
    conn = sqlite3.connect(app.config["DATABASE_PATH"])
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def _migrate_shares(conn: sqlite3.Connection) -> None:
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'shares'"
    ).fetchone()
    schema = row["sql"] if row else ""
    if not schema or "commenter" in schema.lower():
        return

    conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    conn.executescript(
        """
        ALTER TABLE shares RENAME TO shares_legacy;
        CREATE TABLE shares (
            document_id INTEGER NOT NULL,
            user_id INTEGER NOT NULL,
            permission TEXT NOT NULL CHECK(permission IN ('viewer', 'commenter', 'editor')),
            created_at TEXT NOT NULL,
            PRIMARY KEY(document_id, user_id),
            FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
            FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
        );
        INSERT INTO shares(document_id, user_id, permission, created_at)
        SELECT document_id, user_id, permission, created_at FROM shares_legacy;
        DROP TABLE shares_legacy;
        """
    )
    conn.execute("PRAGMA foreign_keys = ON")


def init_db(app: Flask) -> None:
    Path(app.config["DATABASE_PATH"]).parent.mkdir(parents=True, exist_ok=True)
    with get_db(app) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                content_html TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                FOREIGN KEY (owner_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS shares (
                document_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                permission TEXT NOT NULL CHECK(permission IN ('viewer', 'commenter', 'editor')),
                created_at TEXT NOT NULL,
                PRIMARY KEY(document_id, user_id),
                FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            """
        )
        _migrate_shares(conn)
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS document_versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL,
                version_number INTEGER NOT NULL,
                title TEXT NOT NULL,
                content_html TEXT NOT NULL,
                created_by INTEGER NOT NULL,
                reason TEXT NOT NULL DEFAULT 'save',
                created_at TEXT NOT NULL,
                UNIQUE(document_id, version_number),
                FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
                FOREIGN KEY (created_by) REFERENCES users(id) ON DELETE RESTRICT
            );

            CREATE TABLE IF NOT EXISTS comments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL,
                author_id INTEGER NOT NULL,
                body TEXT NOT NULL,
                quoted_text TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open', 'resolved')),
                created_at TEXT NOT NULL,
                resolved_at TEXT,
                resolved_by INTEGER,
                FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
                FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (resolved_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS suggestions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL,
                author_id INTEGER NOT NULL,
                original_text TEXT NOT NULL,
                suggested_text TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending', 'accepted', 'rejected')),
                created_at TEXT NOT NULL,
                resolved_at TEXT,
                resolved_by INTEGER,
                FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
                FOREIGN KEY (author_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (resolved_by) REFERENCES users(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS presence (
                document_id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                session_id TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                PRIMARY KEY(document_id, user_id, session_id),
                FOREIGN KEY (document_id) REFERENCES documents(id) ON DELETE CASCADE,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_versions_document ON document_versions(document_id, version_number DESC);
            CREATE INDEX IF NOT EXISTS idx_comments_document ON comments(document_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_suggestions_document ON suggestions(document_id, created_at DESC);
            CREATE INDEX IF NOT EXISTS idx_presence_document ON presence(document_id, last_seen DESC);
            """
        )

        seeded_users = [
            ("Avery Owner", "avery@ajaia.test"),
            ("Blake Collaborator", "blake@ajaia.test"),
            ("Casey Reviewer", "casey@ajaia.test"),
            ("Drew Commenter", "drew@ajaia.test"),
        ]
        conn.executemany(
            "INSERT OR IGNORE INTO users(name, email) VALUES (?, ?)", seeded_users
        )

        documents_without_history = conn.execute(
            """
            SELECT d.id, d.title, d.content_html, d.owner_id, d.created_at
            FROM documents d
            WHERE NOT EXISTS (
                SELECT 1 FROM document_versions v WHERE v.document_id = d.id
            )
            """
        ).fetchall()
        for document in documents_without_history:
            conn.execute(
                """
                INSERT INTO document_versions(
                    document_id, version_number, title, content_html,
                    created_by, reason, created_at
                ) VALUES (?, 1, ?, ?, ?, 'initial snapshot', ?)
                """,
                (
                    document["id"], document["title"], document["content_html"],
                    document["owner_id"], document["created_at"],
                ),
            )


def create_app(test_config: dict[str, Any] | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(
        DATABASE_PATH=os.getenv(
            "DATABASE_PATH", str(Path(__file__).with_name("data") / "ajaia_docs.db")
        ),
        MAX_CONTENT_LENGTH=MAX_UPLOAD_BYTES,
        JSON_SORT_KEYS=False,
    )
    if test_config:
        app.config.update(test_config)

    init_db(app)

    @app.errorhandler(RequestEntityTooLarge)
    def handle_large_file(_: RequestEntityTooLarge):
        return jsonify({"error": "File is too large. Maximum size is 2 MB."}), 413

    @app.errorhandler(404)
    def handle_404(_):
        if request.path.startswith("/api/"):
            return jsonify({"error": "Resource not found."}), 404
        return render_template("index.html"), 404

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/health")
    def health():
        return jsonify({"status": "ok"})

    @app.get("/api/users")
    def list_users():
        with get_db(app) as conn:
            rows = conn.execute("SELECT id, name, email FROM users ORDER BY id").fetchall()
        return jsonify([dict(row) for row in rows])

    @app.get("/api/documents")
    def list_documents():
        user_id = _required_int_arg("user_id")
        if isinstance(user_id, tuple):
            return user_id
        with get_db(app) as conn:
            rows = conn.execute(
                """
                SELECT d.id, d.title, d.owner_id, u.name AS owner_name,
                       u.email AS owner_email, d.updated_at,
                       CASE WHEN d.owner_id = ? THEN 'owned' ELSE 'shared' END AS relationship,
                       CASE WHEN d.owner_id = ? THEN 'owner' ELSE s.permission END AS permission
                FROM documents d
                JOIN users u ON u.id = d.owner_id
                LEFT JOIN shares s ON s.document_id = d.id AND s.user_id = ?
                WHERE d.owner_id = ? OR s.user_id = ?
                ORDER BY d.updated_at DESC
                """,
                (user_id, user_id, user_id, user_id, user_id),
            ).fetchall()
        return jsonify([dict(row) for row in rows])

    @app.post("/api/documents")
    def create_document():
        payload = request.get_json(silent=True) or {}
        user_id = _coerce_positive_int(payload.get("user_id"))
        title = _clean_title(payload.get("title", "Untitled document"))
        content_html = sanitize_html(str(payload.get("content_html", "")))
        if not user_id:
            return jsonify({"error": "A valid user_id is required."}), 400
        with get_db(app) as conn:
            if not _user_exists(conn, user_id):
                return jsonify({"error": "User not found."}), 404
            now = utc_now()
            cursor = conn.execute(
                """
                INSERT INTO documents(owner_id, title, content_html, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, title, content_html, now, now),
            )
            document_id = int(cursor.lastrowid)
            _create_version(conn, document_id, title, content_html, user_id, "created")
            row = _fetch_document(conn, document_id, user_id)
        return jsonify(dict(row)), 201

    @app.get("/api/documents/<int:document_id>")
    def get_document(document_id: int):
        user_id = _required_int_arg("user_id")
        if isinstance(user_id, tuple):
            return user_id
        with get_db(app) as conn:
            row = _fetch_document(conn, document_id, user_id)
        if not row:
            return jsonify({"error": "Document not found or access denied."}), 404
        return jsonify(dict(row))

    @app.put("/api/documents/<int:document_id>")
    def update_document(document_id: int):
        payload = request.get_json(silent=True) or {}
        user_id = _coerce_positive_int(payload.get("user_id"))
        if not user_id:
            return jsonify({"error": "A valid user_id is required."}), 400

        with get_db(app) as conn:
            access = _get_access(conn, document_id, user_id)
            if access not in EDIT_PERMISSIONS:
                return jsonify({"error": "You do not have edit access."}), 403

            current = conn.execute(
                "SELECT title, content_html FROM documents WHERE id = ?", (document_id,)
            ).fetchone()
            if not current:
                return jsonify({"error": "Document not found."}), 404

            title = _clean_title(payload.get("title", current["title"]))
            content_html = sanitize_html(
                str(payload.get("content_html", current["content_html"]))
            )
            changed = title != current["title"] or content_html != current["content_html"]
            if changed:
                conn.execute(
                    """
                    UPDATE documents SET title = ?, content_html = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (title, content_html, utc_now(), document_id),
                )
                reason = _clean_text(payload.get("reason", "autosave"), 80) or "autosave"
                _create_version(conn, document_id, title, content_html, user_id, reason)
            row = _fetch_document(conn, document_id, user_id)
        return jsonify(dict(row))

    @app.delete("/api/documents/<int:document_id>")
    def delete_document(document_id: int):
        payload = request.get_json(silent=True) or {}
        user_id = _coerce_positive_int(payload.get("user_id"))
        if not user_id:
            return jsonify({"error": "A valid user_id is required."}), 400
        with get_db(app) as conn:
            if _get_access(conn, document_id, user_id) != "owner":
                return jsonify({"error": "Only the owner can delete this document."}), 403
            conn.execute("DELETE FROM documents WHERE id = ?", (document_id,))
        return "", 204

    @app.get("/api/documents/<int:document_id>/shares")
    def list_shares(document_id: int):
        user_id = _required_int_arg("user_id")
        if isinstance(user_id, tuple):
            return user_id
        with get_db(app) as conn:
            if _get_access(conn, document_id, user_id) != "owner":
                return jsonify({"error": "Only the owner can view sharing settings."}), 403
            rows = conn.execute(
                """
                SELECT u.id, u.name, u.email, s.permission, s.created_at
                FROM shares s
                JOIN users u ON u.id = s.user_id
                WHERE s.document_id = ? ORDER BY u.name
                """,
                (document_id,),
            ).fetchall()
        return jsonify([dict(row) for row in rows])

    @app.post("/api/documents/<int:document_id>/share")
    def share_document(document_id: int):
        payload = request.get_json(silent=True) or {}
        owner_user_id = _coerce_positive_int(payload.get("owner_user_id"))
        email = str(payload.get("email", "")).strip().lower()
        permission = str(payload.get("permission", "viewer")).strip().lower()
        if not owner_user_id or not email:
            return jsonify({"error": "owner_user_id and email are required."}), 400
        if permission not in SHARE_PERMISSIONS:
            return jsonify({"error": "permission must be viewer, commenter, or editor."}), 400

        with get_db(app) as conn:
            if _get_access(conn, document_id, owner_user_id) != "owner":
                return jsonify({"error": "Only the owner can share this document."}), 403
            user = conn.execute(
                "SELECT id, name, email FROM users WHERE lower(email) = ?", (email,)
            ).fetchone()
            if not user:
                return jsonify({"error": "No seeded user exists with that email."}), 404
            if user["id"] == owner_user_id:
                return jsonify({"error": "The owner already has access."}), 400
            conn.execute(
                """
                INSERT INTO shares(document_id, user_id, permission, created_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(document_id, user_id)
                DO UPDATE SET permission = excluded.permission,
                              created_at = excluded.created_at
                """,
                (document_id, user["id"], permission, utc_now()),
            )
        return jsonify({"message": f"Shared with {user['email']} as {permission}."})

    @app.delete("/api/documents/<int:document_id>/share/<int:shared_user_id>")
    def revoke_share(document_id: int, shared_user_id: int):
        payload = request.get_json(silent=True) or {}
        owner_user_id = _coerce_positive_int(payload.get("owner_user_id"))
        if not owner_user_id:
            return jsonify({"error": "A valid owner_user_id is required."}), 400
        with get_db(app) as conn:
            if _get_access(conn, document_id, owner_user_id) != "owner":
                return jsonify({"error": "Only the owner can change sharing settings."}), 403
            conn.execute(
                "DELETE FROM shares WHERE document_id = ? AND user_id = ?",
                (document_id, shared_user_id),
            )
        return "", 204

    @app.get("/api/documents/<int:document_id>/versions")
    def list_versions(document_id: int):
        user_id = _required_int_arg("user_id")
        if isinstance(user_id, tuple):
            return user_id
        with get_db(app) as conn:
            if not _get_access(conn, document_id, user_id):
                return jsonify({"error": "Document not found or access denied."}), 404
            rows = conn.execute(
                """
                SELECT v.id, v.version_number, v.title, v.content_html,
                       v.reason, v.created_at, u.id AS created_by,
                       u.name AS created_by_name
                FROM document_versions v
                JOIN users u ON u.id = v.created_by
                WHERE v.document_id = ?
                ORDER BY v.version_number DESC
                """,
                (document_id,),
            ).fetchall()
        versions = []
        for row in rows:
            item = dict(row)
            item["preview"] = _plain_text(item["content_html"])[:180]
            versions.append(item)
        return jsonify(versions)

    @app.post("/api/documents/<int:document_id>/versions/<int:version_id>/restore")
    def restore_version(document_id: int, version_id: int):
        payload = request.get_json(silent=True) or {}
        user_id = _coerce_positive_int(payload.get("user_id"))
        if not user_id:
            return jsonify({"error": "A valid user_id is required."}), 400
        with get_db(app) as conn:
            if _get_access(conn, document_id, user_id) not in EDIT_PERMISSIONS:
                return jsonify({"error": "You do not have permission to restore versions."}), 403
            version = conn.execute(
                """
                SELECT version_number, title, content_html
                FROM document_versions
                WHERE id = ? AND document_id = ?
                """,
                (version_id, document_id),
            ).fetchone()
            if not version:
                return jsonify({"error": "Version not found."}), 404
            conn.execute(
                """
                UPDATE documents SET title = ?, content_html = ?, updated_at = ?
                WHERE id = ?
                """,
                (version["title"], version["content_html"], utc_now(), document_id),
            )
            _create_version(
                conn, document_id, version["title"], version["content_html"],
                user_id, f"restored version {version['version_number']}"
            )
            row = _fetch_document(conn, document_id, user_id)
        return jsonify(dict(row))

    @app.get("/api/documents/<int:document_id>/comments")
    def list_comments(document_id: int):
        user_id = _required_int_arg("user_id")
        if isinstance(user_id, tuple):
            return user_id
        with get_db(app) as conn:
            if not _get_access(conn, document_id, user_id):
                return jsonify({"error": "Document not found or access denied."}), 404
            rows = conn.execute(
                """
                SELECT c.id, c.body, c.quoted_text, c.status, c.created_at,
                       c.resolved_at, c.author_id, a.name AS author_name,
                       r.name AS resolved_by_name
                FROM comments c
                JOIN users a ON a.id = c.author_id
                LEFT JOIN users r ON r.id = c.resolved_by
                WHERE c.document_id = ?
                ORDER BY CASE c.status WHEN 'open' THEN 0 ELSE 1 END,
                         c.created_at DESC
                """,
                (document_id,),
            ).fetchall()
        return jsonify([dict(row) for row in rows])

    @app.post("/api/documents/<int:document_id>/comments")
    def create_comment(document_id: int):
        payload = request.get_json(silent=True) or {}
        user_id = _coerce_positive_int(payload.get("user_id"))
        body = _clean_text(payload.get("body"), 2000)
        quoted_text = _clean_text(payload.get("quoted_text"), 500)
        if not user_id or not body:
            return jsonify({"error": "user_id and comment body are required."}), 400
        with get_db(app) as conn:
            if _get_access(conn, document_id, user_id) not in COMMENT_PERMISSIONS:
                return jsonify({"error": "You do not have permission to comment."}), 403
            cursor = conn.execute(
                """
                INSERT INTO comments(document_id, author_id, body, quoted_text, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (document_id, user_id, body, quoted_text, utc_now()),
            )
            row = conn.execute(
                """
                SELECT c.id, c.body, c.quoted_text, c.status, c.created_at,
                       c.author_id, u.name AS author_name
                FROM comments c JOIN users u ON u.id = c.author_id
                WHERE c.id = ?
                """,
                (cursor.lastrowid,),
            ).fetchone()
        return jsonify(dict(row)), 201

    @app.patch("/api/documents/<int:document_id>/comments/<int:comment_id>")
    def update_comment(document_id: int, comment_id: int):
        payload = request.get_json(silent=True) or {}
        user_id = _coerce_positive_int(payload.get("user_id"))
        status = str(payload.get("status", "")).strip().lower()
        if not user_id or status not in {"open", "resolved"}:
            return jsonify({"error": "A valid user_id and status are required."}), 400
        with get_db(app) as conn:
            access = _get_access(conn, document_id, user_id)
            comment = conn.execute(
                "SELECT author_id FROM comments WHERE id = ? AND document_id = ?",
                (comment_id, document_id),
            ).fetchone()
            if not comment:
                return jsonify({"error": "Comment not found."}), 404
            if access not in EDIT_PERMISSIONS and comment["author_id"] != user_id:
                return jsonify({"error": "You cannot change this comment."}), 403
            resolved_at = utc_now() if status == "resolved" else None
            resolved_by = user_id if status == "resolved" else None
            conn.execute(
                """
                UPDATE comments
                SET status = ?, resolved_at = ?, resolved_by = ?
                WHERE id = ?
                """,
                (status, resolved_at, resolved_by, comment_id),
            )
        return jsonify({"message": f"Comment marked {status}."})

    @app.get("/api/documents/<int:document_id>/suggestions")
    def list_suggestions(document_id: int):
        user_id = _required_int_arg("user_id")
        if isinstance(user_id, tuple):
            return user_id
        with get_db(app) as conn:
            if not _get_access(conn, document_id, user_id):
                return jsonify({"error": "Document not found or access denied."}), 404
            rows = conn.execute(
                """
                SELECT s.id, s.original_text, s.suggested_text, s.status,
                       s.created_at, s.resolved_at, s.author_id,
                       a.name AS author_name, r.name AS resolved_by_name
                FROM suggestions s
                JOIN users a ON a.id = s.author_id
                LEFT JOIN users r ON r.id = s.resolved_by
                WHERE s.document_id = ?
                ORDER BY CASE s.status WHEN 'pending' THEN 0 ELSE 1 END,
                         s.created_at DESC
                """,
                (document_id,),
            ).fetchall()
        return jsonify([dict(row) for row in rows])

    @app.post("/api/documents/<int:document_id>/suggestions")
    def create_suggestion(document_id: int):
        payload = request.get_json(silent=True) or {}
        user_id = _coerce_positive_int(payload.get("user_id"))
        original_text = _clean_text(payload.get("original_text"), 1000)
        suggested_text = _clean_text(payload.get("suggested_text"), 1000, preserve_edges=True)
        if not user_id or not original_text:
            return jsonify({"error": "Select text before creating a suggestion."}), 400
        if suggested_text is None:
            return jsonify({"error": "Suggested replacement is required."}), 400
        with get_db(app) as conn:
            if _get_access(conn, document_id, user_id) not in COMMENT_PERMISSIONS:
                return jsonify({"error": "You do not have permission to suggest changes."}), 403
            cursor = conn.execute(
                """
                INSERT INTO suggestions(
                    document_id, author_id, original_text, suggested_text, created_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (document_id, user_id, original_text, suggested_text, utc_now()),
            )
            row = conn.execute(
                """
                SELECT s.id, s.original_text, s.suggested_text, s.status,
                       s.created_at, s.author_id, u.name AS author_name
                FROM suggestions s JOIN users u ON u.id = s.author_id
                WHERE s.id = ?
                """,
                (cursor.lastrowid,),
            ).fetchone()
        return jsonify(dict(row)), 201

    @app.patch("/api/documents/<int:document_id>/suggestions/<int:suggestion_id>")
    def update_suggestion(document_id: int, suggestion_id: int):
        payload = request.get_json(silent=True) or {}
        user_id = _coerce_positive_int(payload.get("user_id"))
        action = str(payload.get("action", "")).strip().lower()
        if not user_id or action not in {"accept", "reject"}:
            return jsonify({"error": "A valid user_id and action are required."}), 400
        with get_db(app) as conn:
            if _get_access(conn, document_id, user_id) not in EDIT_PERMISSIONS:
                return jsonify({"error": "Only an owner or editor can review suggestions."}), 403
            suggestion = conn.execute(
                """
                SELECT original_text, suggested_text, status
                FROM suggestions WHERE id = ? AND document_id = ?
                """,
                (suggestion_id, document_id),
            ).fetchone()
            if not suggestion:
                return jsonify({"error": "Suggestion not found."}), 404
            if suggestion["status"] != "pending":
                return jsonify({"error": "This suggestion has already been reviewed."}), 409

            if action == "accept":
                document = conn.execute(
                    "SELECT title, content_html FROM documents WHERE id = ?", (document_id,)
                ).fetchone()
                replaced = _replace_text_in_html(
                    document["content_html"], suggestion["original_text"],
                    suggestion["suggested_text"]
                )
                if replaced is None:
                    return jsonify({
                        "error": "The selected text changed and can no longer be replaced automatically."
                    }), 409
                now = utc_now()
                conn.execute(
                    "UPDATE documents SET content_html = ?, updated_at = ? WHERE id = ?",
                    (sanitize_html(replaced), now, document_id),
                )
                _create_version(
                    conn, document_id, document["title"], sanitize_html(replaced),
                    user_id, f"accepted suggestion {suggestion_id}"
                )

            status = "accepted" if action == "accept" else "rejected"
            conn.execute(
                """
                UPDATE suggestions
                SET status = ?, resolved_at = ?, resolved_by = ?
                WHERE id = ?
                """,
                (status, utc_now(), user_id, suggestion_id),
            )
            row = _fetch_document(conn, document_id, user_id)
        return jsonify({"message": f"Suggestion {status}.", "document": dict(row)})

    @app.post("/api/documents/<int:document_id>/presence")
    def heartbeat_presence(document_id: int):
        payload = request.get_json(silent=True) or {}
        user_id = _coerce_positive_int(payload.get("user_id"))
        session_id = _clean_session_id(payload.get("session_id"))
        if not user_id or not session_id:
            return jsonify({"error": "A valid user_id and session_id are required."}), 400
        with get_db(app) as conn:
            if not _get_access(conn, document_id, user_id):
                return jsonify({"error": "Document not found or access denied."}), 404
            _cleanup_presence(conn)
            conn.execute(
                """
                INSERT INTO presence(document_id, user_id, session_id, last_seen)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(document_id, user_id, session_id)
                DO UPDATE SET last_seen = excluded.last_seen
                """,
                (document_id, user_id, session_id, utc_now()),
            )
        return jsonify({"status": "active"})

    @app.get("/api/documents/<int:document_id>/presence")
    def list_presence(document_id: int):
        user_id = _required_int_arg("user_id")
        if isinstance(user_id, tuple):
            return user_id
        with get_db(app) as conn:
            if not _get_access(conn, document_id, user_id):
                return jsonify({"error": "Document not found or access denied."}), 404
            _cleanup_presence(conn)
            rows = conn.execute(
                """
                SELECT u.id, u.name, u.email, MAX(p.last_seen) AS last_seen,
                       COUNT(*) AS sessions
                FROM presence p JOIN users u ON u.id = p.user_id
                WHERE p.document_id = ?
                GROUP BY u.id, u.name, u.email
                ORDER BY MAX(p.last_seen) DESC
                """,
                (document_id,),
            ).fetchall()
        return jsonify([dict(row) for row in rows])

    @app.post("/api/documents/<int:document_id>/presence/leave")
    def leave_presence(document_id: int):
        payload = request.get_json(silent=True) or {}
        user_id = _coerce_positive_int(payload.get("user_id"))
        session_id = _clean_session_id(payload.get("session_id"))
        if not user_id or not session_id:
            return jsonify({"error": "A valid user_id and session_id are required."}), 400
        with get_db(app) as conn:
            conn.execute(
                """
                DELETE FROM presence
                WHERE document_id = ? AND user_id = ? AND session_id = ?
                """,
                (document_id, user_id, session_id),
            )
        return "", 204

    @app.get("/api/documents/<int:document_id>/export")
    def export_document(document_id: int):
        user_id = _required_int_arg("user_id")
        if isinstance(user_id, tuple):
            return user_id
        export_format = str(request.args.get("format", "markdown")).strip().lower()
        if export_format not in {"markdown", "pdf"}:
            return jsonify({"error": "format must be markdown or pdf."}), 400
        with get_db(app) as conn:
            document = _fetch_document(conn, document_id, user_id)
        if not document:
            return jsonify({"error": "Document not found or access denied."}), 404

        safe_stem = secure_filename(document["title"]) or f"document-{document_id}"
        if export_format == "markdown":
            body = html_to_markdown(
                document["content_html"], heading_style="ATX", bullets="-"
            ).strip()
            output = f"# {document['title']}\n\n{body}\n".encode("utf-8")
            return send_file(
                io.BytesIO(output), mimetype="text/markdown; charset=utf-8",
                as_attachment=True, download_name=f"{safe_stem}.md"
            )

        pdf_bytes = _html_to_pdf(document["title"], document["content_html"])
        return send_file(
            io.BytesIO(pdf_bytes), mimetype="application/pdf",
            as_attachment=True, download_name=f"{safe_stem}.pdf"
        )

    @app.post("/api/import")
    def import_document():
        user_id = _coerce_positive_int(request.form.get("user_id"))
        uploaded = request.files.get("file")
        if not user_id:
            return jsonify({"error": "A valid user_id is required."}), 400
        if not uploaded or not uploaded.filename:
            return jsonify({"error": "Choose a .txt, .md, or .docx file."}), 400

        filename = secure_filename(uploaded.filename)
        extension = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if extension not in ALLOWED_EXTENSIONS:
            return jsonify({"error": "Unsupported file type. Use .txt, .md, or .docx."}), 400

        raw = uploaded.read()
        if len(raw) > MAX_UPLOAD_BYTES:
            return jsonify({"error": "File is too large. Maximum size is 2 MB."}), 413

        try:
            content_html = _file_to_html(raw, extension)
        except Exception as exc:
            app.logger.warning("Import failed: %s", exc)
            return jsonify({"error": "The file could not be parsed."}), 400

        title = _clean_title(Path(filename).stem or "Imported document")
        safe_content = sanitize_html(content_html)
        with get_db(app) as conn:
            if not _user_exists(conn, user_id):
                return jsonify({"error": "User not found."}), 404
            now = utc_now()
            cursor = conn.execute(
                """
                INSERT INTO documents(owner_id, title, content_html, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, title, safe_content, now, now),
            )
            document_id = int(cursor.lastrowid)
            _create_version(conn, document_id, title, safe_content, user_id, "imported")
            row = _fetch_document(conn, document_id, user_id)
        return jsonify(dict(row)), 201

    return app


def _required_int_arg(name: str):
    value = _coerce_positive_int(request.args.get(name))
    if not value:
        return jsonify({"error": f"A valid {name} is required."}), 400
    return value


def _coerce_positive_int(value: Any) -> int | None:
    try:
        parsed = int(value)
        return parsed if parsed > 0 else None
    except (TypeError, ValueError):
        return None


def _clean_title(value: Any) -> str:
    title = " ".join(str(value or "Untitled document").strip().split())
    return title[:120] or "Untitled document"


def _clean_text(value: Any, max_length: int, preserve_edges: bool = False) -> str | None:
    if value is None:
        return None if preserve_edges else ""
    text = str(value)
    if not preserve_edges:
        text = text.strip()
    return text[:max_length]


def _clean_session_id(value: Any) -> str | None:
    session_id = str(value or "").strip()
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,80}", session_id):
        return None
    return session_id


def _user_exists(conn: sqlite3.Connection, user_id: int) -> bool:
    return conn.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone() is not None


def _get_access(conn: sqlite3.Connection, document_id: int, user_id: int) -> str | None:
    row = conn.execute(
        """
        SELECT CASE WHEN d.owner_id = ? THEN 'owner' ELSE s.permission END AS permission
        FROM documents d
        LEFT JOIN shares s ON s.document_id = d.id AND s.user_id = ?
        WHERE d.id = ? AND (d.owner_id = ? OR s.user_id = ?)
        """,
        (user_id, user_id, document_id, user_id, user_id),
    ).fetchone()
    return row["permission"] if row else None


def _fetch_document(conn: sqlite3.Connection, document_id: int, user_id: int):
    return conn.execute(
        """
        SELECT d.id, d.title, d.content_html, d.owner_id,
               u.name AS owner_name, u.email AS owner_email,
               d.created_at, d.updated_at,
               CASE WHEN d.owner_id = ? THEN 'owned' ELSE 'shared' END AS relationship,
               CASE WHEN d.owner_id = ? THEN 'owner' ELSE s.permission END AS permission
        FROM documents d
        JOIN users u ON u.id = d.owner_id
        LEFT JOIN shares s ON s.document_id = d.id AND s.user_id = ?
        WHERE d.id = ? AND (d.owner_id = ? OR s.user_id = ?)
        """,
        (user_id, user_id, user_id, document_id, user_id, user_id),
    ).fetchone()


def _create_version(
    conn: sqlite3.Connection,
    document_id: int,
    title: str,
    content_html: str,
    user_id: int,
    reason: str,
) -> None:
    next_number = conn.execute(
        """
        SELECT COALESCE(MAX(version_number), 0) + 1
        FROM document_versions WHERE document_id = ?
        """,
        (document_id,),
    ).fetchone()[0]
    conn.execute(
        """
        INSERT INTO document_versions(
            document_id, version_number, title, content_html,
            created_by, reason, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            document_id, next_number, title, content_html,
            user_id, _clean_text(reason, 80) or "save", utc_now(),
        ),
    )


def _cleanup_presence(conn: sqlite3.Connection) -> None:
    cutoff = (datetime.now(timezone.utc) - timedelta(seconds=PRESENCE_TTL_SECONDS)).isoformat()
    conn.execute("DELETE FROM presence WHERE last_seen < ?", (cutoff,))


def _plain_text(content_html: str) -> str:
    soup = BeautifulSoup(content_html or "", "html.parser")
    return " ".join(soup.get_text(" ", strip=True).split())


def _replace_text_in_html(content_html: str, original: str, replacement: str) -> str | None:
    soup = BeautifulSoup(content_html or "", "html.parser")
    for node in soup.find_all(string=True):
        if not isinstance(node, NavigableString):
            continue
        text = str(node)
        if original in text:
            node.replace_with(NavigableString(text.replace(original, replacement, 1)))
            return str(soup)
    return None


def _html_to_pdf(title: str, content_html: str) -> bytes:
    buffer = io.BytesIO()
    document = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=20 * mm,
        bottomMargin=20 * mm,
        title=title,
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "DocumentTitle", parent=styles["Title"], alignment=TA_CENTER,
        spaceAfter=12
    )
    story: list[Any] = [Paragraph(html.escape(title), title_style), Spacer(1, 6)]
    soup = BeautifulSoup(content_html or "", "html.parser")

    for element in soup.find_all(recursive=False):
        name = getattr(element, "name", None)
        text = element.get_text(" ", strip=True) if name else str(element).strip()
        if not text:
            continue
        safe_text = html.escape(text)
        if name in {"h1", "h2", "h3"}:
            story.append(Paragraph(safe_text, styles[f"Heading{min(int(name[1]), 3)}"]))
        elif name in {"ul", "ol"}:
            items = [
                ListItem(Paragraph(html.escape(li.get_text(" ", strip=True)), styles["BodyText"]))
                for li in element.find_all("li", recursive=False)
            ]
            if items:
                story.append(ListFlowable(
                    items,
                    bulletType="bullet" if name == "ul" else "1",
                    leftIndent=18,
                ))
        elif name in {"pre", "code"}:
            story.append(Paragraph(f"<font name='Courier'>{safe_text}</font>", styles["BodyText"]))
        else:
            story.append(Paragraph(safe_text, styles["BodyText"]))
        story.append(Spacer(1, 5))

    if len(story) == 2:
        story.append(Paragraph("", styles["BodyText"]))
    document.build(story)
    return buffer.getvalue()


def _file_to_html(raw: bytes, extension: str) -> str:
    if extension == "txt":
        text = raw.decode("utf-8-sig")
        paragraphs = [f"<p>{html.escape(line)}</p>" for line in text.splitlines()]
        return "".join(paragraphs) or "<p></p>"
    if extension == "md":
        text = raw.decode("utf-8-sig")
        return markdown.markdown(text, extensions=["extra", "sane_lists"])
    if extension == "docx":
        doc = DocxDocument(io.BytesIO(raw))
        parts: list[str] = []
        for paragraph in doc.paragraphs:
            text = html.escape(paragraph.text)
            style = (paragraph.style.name or "").lower() if paragraph.style else ""
            if style.startswith("heading"):
                try:
                    level = min(max(int(style.split()[-1]), 1), 3)
                except (ValueError, IndexError):
                    level = 2
                parts.append(f"<h{level}>{text}</h{level}>")
            elif "list" in style:
                parts.append(f"<ul><li>{text}</li></ul>")
            else:
                parts.append(f"<p>{text}</p>")
        return "".join(parts) or "<p></p>"
    raise ValueError("Unsupported file extension")


app = create_app()

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.getenv("PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG") == "1",
    )

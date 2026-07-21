from __future__ import annotations

import io

import pytest

from app import create_app


@pytest.fixture()
def app(tmp_path):
    return create_app({
        "TESTING": True,
        "DATABASE_PATH": str(tmp_path / "test.db"),
    })


@pytest.fixture()
def client(app):
    return app.test_client()


def users(client):
    response = client.get("/api/users")
    assert response.status_code == 200
    return response.get_json()


def create_doc(client, user_id: int, title: str = "Project brief"):
    response = client.post(
        "/api/documents",
        json={"user_id": user_id, "title": title, "content_html": "<h1>Hello</h1><p>Original sentence</p>"},
    )
    assert response.status_code == 201
    return response.get_json()


def share(client, doc_id: int, owner_id: int, user_email: str, permission: str):
    response = client.post(
        f"/api/documents/{doc_id}/share",
        json={
            "owner_user_id": owner_id,
            "email": user_email,
            "permission": permission,
        },
    )
    assert response.status_code == 200


def test_owner_can_create_and_reopen_document(client):
    owner = users(client)[0]
    created = create_doc(client, owner["id"])

    reopened = client.get(f"/api/documents/{created['id']}?user_id={owner['id']}")

    assert reopened.status_code == 200
    assert reopened.get_json()["title"] == "Project brief"
    assert reopened.get_json()["permission"] == "owner"


def test_editor_can_update_commenter_can_comment_and_viewer_is_read_only(client):
    owner, editor, viewer, commenter = users(client)
    doc = create_doc(client, owner["id"])

    share(client, doc["id"], owner["id"], editor["email"], "editor")
    share(client, doc["id"], owner["id"], viewer["email"], "viewer")
    share(client, doc["id"], owner["id"], commenter["email"], "commenter")

    editor_update = client.put(
        f"/api/documents/{doc['id']}",
        json={"user_id": editor["id"], "title": "Edited title", "content_html": "<p>Updated</p>"},
    )
    commenter_update = client.put(
        f"/api/documents/{doc['id']}",
        json={"user_id": commenter["id"], "title": "Not allowed"},
    )
    viewer_comment = client.post(
        f"/api/documents/{doc['id']}/comments",
        json={"user_id": viewer["id"], "body": "Not allowed"},
    )
    commenter_comment = client.post(
        f"/api/documents/{doc['id']}/comments",
        json={"user_id": commenter["id"], "body": "Please clarify", "quoted_text": "Updated"},
    )

    assert editor_update.status_code == 200
    assert editor_update.get_json()["title"] == "Edited title"
    assert commenter_update.status_code == 403
    assert viewer_comment.status_code == 403
    assert commenter_comment.status_code == 201


def test_suggestion_acceptance_updates_document_and_history(client):
    owner, _, _, commenter = users(client)
    doc = create_doc(client, owner["id"])
    share(client, doc["id"], owner["id"], commenter["email"], "commenter")

    suggestion = client.post(
        f"/api/documents/{doc['id']}/suggestions",
        json={
            "user_id": commenter["id"],
            "original_text": "Original sentence",
            "suggested_text": "Improved sentence",
        },
    )
    assert suggestion.status_code == 201

    accepted = client.patch(
        f"/api/documents/{doc['id']}/suggestions/{suggestion.get_json()['id']}",
        json={"user_id": owner["id"], "action": "accept"},
    )
    versions = client.get(
        f"/api/documents/{doc['id']}/versions?user_id={owner['id']}"
    )

    assert accepted.status_code == 200
    assert "Improved sentence" in accepted.get_json()["document"]["content_html"]
    assert versions.status_code == 200
    assert len(versions.get_json()) >= 2
    assert versions.get_json()[0]["reason"].startswith("accepted suggestion")


def test_version_restore_returns_prior_content(client):
    owner = users(client)[0]
    doc = create_doc(client, owner["id"])

    changed = client.put(
        f"/api/documents/{doc['id']}",
        json={"user_id": owner["id"], "content_html": "<p>Second version</p>"},
    )
    assert changed.status_code == 200

    versions = client.get(
        f"/api/documents/{doc['id']}/versions?user_id={owner['id']}"
    ).get_json()
    original_version = versions[-1]

    restored = client.post(
        f"/api/documents/{doc['id']}/versions/{original_version['id']}/restore",
        json={"user_id": owner["id"]},
    )

    assert restored.status_code == 200
    assert "Original sentence" in restored.get_json()["content_html"]


def test_presence_reports_active_users(client):
    owner, editor, *_ = users(client)
    doc = create_doc(client, owner["id"])
    share(client, doc["id"], owner["id"], editor["email"], "editor")

    for user, session in [(owner, "owner_session_1"), (editor, "editor_session_1")]:
        response = client.post(
            f"/api/documents/{doc['id']}/presence",
            json={"user_id": user["id"], "session_id": session},
        )
        assert response.status_code == 200

    active = client.get(
        f"/api/documents/{doc['id']}/presence?user_id={owner['id']}"
    )

    assert active.status_code == 200
    assert {person["id"] for person in active.get_json()} == {owner["id"], editor["id"]}


def test_exports_markdown_and_pdf(client):
    owner = users(client)[0]
    doc = create_doc(client, owner["id"])

    markdown_response = client.get(
        f"/api/documents/{doc['id']}/export?user_id={owner['id']}&format=markdown"
    )
    pdf_response = client.get(
        f"/api/documents/{doc['id']}/export?user_id={owner['id']}&format=pdf"
    )

    assert markdown_response.status_code == 200
    assert markdown_response.mimetype == "text/markdown"
    assert b"# Project brief" in markdown_response.data
    assert pdf_response.status_code == 200
    assert pdf_response.mimetype == "application/pdf"
    assert pdf_response.data.startswith(b"%PDF")


def test_unsafe_html_is_sanitized(client):
    owner = users(client)[0]
    doc = create_doc(client, owner["id"])

    response = client.put(
        f"/api/documents/{doc['id']}",
        json={
            "user_id": owner["id"],
            "content_html": '<p>Safe</p><script>alert(1)</script><a href="javascript:alert(2)">bad</a>',
        },
    )

    assert response.status_code == 200
    content = response.get_json()["content_html"]
    assert "<script" not in content
    assert "javascript:" not in content
    assert "Safe" in content


def test_markdown_import_creates_editable_document(client):
    owner = users(client)[0]
    response = client.post(
        "/api/import",
        data={
            "user_id": str(owner["id"]),
            "file": (io.BytesIO(b"# Imported\n\n- one\n- two"), "notes.md"),
        },
        content_type="multipart/form-data",
    )

    assert response.status_code == 201
    imported = response.get_json()
    assert imported["title"] == "notes"
    assert "<h1>Imported</h1>" in imported["content_html"]
    assert "<li>one</li>" in imported["content_html"]

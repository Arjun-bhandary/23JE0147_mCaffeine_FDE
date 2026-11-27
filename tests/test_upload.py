"""POST /api/pos: every refusal happens before the database or storage is touched.

The happy path and the storage-failure rollback need the real database and bucket; they are checked over
real HTTP (see the Phase 2 evidence), not here.
"""
import pytest

from app import db, pos, storage
from conftest import login

PDF = b"%PDF-1.4\n%fake but starts like a PDF\n"


@pytest.fixture(autouse=True)
def no_database_or_storage(monkeypatch):
    def must_not_be_called(*args, **kwargs):
        raise AssertionError("the upload reached the database or storage")
    monkeypatch.setattr(db, "connect", must_not_be_called)
    monkeypatch.setattr(storage, "upload", must_not_be_called)


def upload(client, content: bytes, filename="po.pdf", field="file"):
    return client.post("/api/pos", files={field: (filename, content, "application/pdf")})


def chunked_multipart(content: bytes, boundary="b0undary"):
    """The same multipart body, sent in chunks with no Content-Length (like a streaming client)."""
    body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"big.pdf\"\r\n"
            f"Content-Type: application/pdf\r\n\r\n").encode() + content + f"\r\n--{boundary}--\r\n".encode()
    chunks = (body[i:i + 65536] for i in range(0, len(body), 65536))
    return chunks, {"Content-Type": f"multipart/form-data; boundary={boundary}"}


def test_not_logged_in_is_401(client, users):
    assert upload(client, PDF).status_code == 401


def test_approver_is_403_even_with_an_oversized_file(client, users):
    login(client, "approver1")
    assert upload(client, PDF).status_code == 403
    assert upload(client, b"%PDF-" + b"0" * (6 * 1024 * 1024)).status_code == 403  # role before size


def test_over_5_mb_is_413_by_content_length(client, users):
    login(client, "creator1")
    r = upload(client, b"%PDF-" + b"0" * (6 * 1024 * 1024))
    assert r.status_code == 413 and r.json() == {"error": pos.TOO_LARGE}


def test_over_5_mb_is_413_while_streaming_without_content_length(client, users):
    login(client, "creator1")
    chunks, headers = chunked_multipart(b"%PDF-" + b"0" * (6 * 1024 * 1024))
    r = client.post("/api/pos", content=chunks, headers=headers)
    assert r.status_code == 413


def test_one_byte_over_5_mb_is_413(client, users):
    login(client, "creator1")
    content = b"%PDF-" + b"0" * (pos.MAX_PDF_BYTES - 5 + 1)  # body still under MAX_BODY_BYTES
    assert len(content) == pos.MAX_PDF_BYTES + 1
    assert upload(client, content).status_code == 413


def test_text_file_renamed_to_pdf_is_415(client, users):
    login(client, "creator1")
    r = upload(client, b"just some text, not a PDF\n", filename="notes.pdf")
    assert r.status_code == 415 and r.json() == {"error": pos.NOT_A_PDF}


@pytest.mark.parametrize("send", [
    lambda c: c.post("/api/pos"),                                            # no body
    lambda c: c.post("/api/pos", json={"file": "x"}),                       # not multipart
    lambda c: upload(c, PDF, field="document"),                              # wrong field name
    lambda c: c.post("/api/pos", data={"file": "a plain text field"}),      # a field, not a file
])
def test_no_file_is_422(client, users, send):
    login(client, "creator1")
    assert send(client).status_code == 422


@pytest.mark.parametrize("raw, clean", [
    ("po.pdf", "po.pdf"),
    ("C:\\Users\\me\\Desktop\\po.pdf", "po.pdf"),
    ("../../etc/passwd.pdf", "passwd.pdf"),
    ("", "upload.pdf"),
    (None, "upload.pdf"),
])
def test_filename_keeps_only_the_name(raw, clean):
    assert pos.clean_filename(raw) == clean


def test_a_file_that_starts_like_a_pdf_but_isnt_one_is_422(client, users):
    login(client, "creator1")
    r = upload(client, b"%PDF-1.4\nthis is not really a PDF")
    assert r.status_code == 422 and "couldn't be opened as a PDF" in r.json()["error"]

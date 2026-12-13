"""Attachments, downloads and the raw api escape hatch."""

from __future__ import annotations

import json

ALICE = {"id": "a" * 26, "username": "alice"}
DM = {"id": "d" * 26, "name": "x__y", "type": "D"}


def _ready(fake):
    fake.on("GET", "/api/v4/users/username/alice", ALICE)
    fake.on("POST", "/api/v4/channels/direct", DM)
    fake.on("POST", "/api/v4/posts", {"id": "newpost", "create_at": 1_700_000_000_000})
    fake.on("POST", "/api/v4/files", {"file_infos": [{"id": "file1"}]})


def test_a_file_is_uploaded_as_multipart_then_referenced_by_the_post(cli, fake, tmp_path):
    _ready(fake)
    doc = tmp_path / "guide.pdf"
    doc.write_bytes(b"%PDF-1.4 hello \x00\x01 bytes")
    r = cli.run("send-dm", "alice", "--message", "see file", "--file", str(doc), "--yes", mutate=True)
    assert r.code == 0
    up = fake.calls("POST", "/api/v4/files")[0]
    assert up.headers["content-type"].startswith("multipart/form-data; boundary=")
    assert doc.read_bytes() in up.body
    assert b'name="channel_id"\r\n\r\n' + b"d" * 26 in up.body
    assert b'filename="guide.pdf"' in up.body
    assert fake.calls("POST", "/api/v4/posts")[0].json()["file_ids"] == ["file1"]
    assert json.loads(cli.audit_file.read_text().splitlines()[-1])["files"] == ["guide.pdf"]


def test_dry_run_with_a_file_uploads_nothing(cli, fake, tmp_path):
    _ready(fake)
    doc = tmp_path / "a.txt"
    doc.write_text("x")
    r = cli.run("send-dm", "alice", "--message", "m", "--file", str(doc), "--dry-run")
    assert r.code == 0 and "attachment: a.txt" in r.out
    assert fake.calls("POST", "/api/v4/files") == []


def test_unsafe_attachments_are_refused_before_anything_is_sent(cli, fake, tmp_path):
    _ready(fake)
    empty = tmp_path / "empty.txt"
    empty.write_bytes(b"")
    real = tmp_path / "real.txt"
    real.write_text("x")
    link = tmp_path / "link.txt"
    link.symlink_to(real)
    for bad in (tmp_path / "missing.txt", empty, link, tmp_path):
        r = cli.run("send-dm", "alice", "--message", "m", "--file", str(bad), "--yes", mutate=True)
        assert r.code == 2, bad
    too_many = []
    for i in range(6):
        f = tmp_path / f"f{i}.txt"
        f.write_text("x")
        too_many += ["--file", str(f)]
    assert cli.run("send-dm", "alice", "--message", "m", *too_many, "--yes", mutate=True).code == 2
    assert fake.calls("POST", "/api/v4/files") == [] and fake.calls("POST", "/api/v4/posts") == []


def test_download_writes_the_file(cli, fake, tmp_path):
    fake.on("GET", "/api/v4/files/fid", b"binary\x00data")
    out = tmp_path / "out.bin"
    r = cli.run("download", "fid", str(out))
    assert r.code == 0 and out.read_bytes() == b"binary\x00data"
    assert "wrote" in r.out


def test_api_get_works_without_confirmation(cli, fake):
    fake.on("GET", "/api/v4/system/ping", {"status": "OK"})
    r = cli.run("api", "GET", "/system/ping")
    assert json.loads(r.out) == {"status": "OK"}


def test_api_changes_need_yes_and_the_switch(cli, fake):
    fake.on("PUT", "/api/v4/users/me/patch", {"ok": True})
    assert cli.run("api", "PUT", "/users/me/patch", "--data", "{}", mutate=True).code == 3
    assert cli.run("api", "PUT", "/users/me/patch", "--data", "{}", "--yes").code == 3
    assert cli.run("api", "PUT", "/users/me/patch", "--data", "{}", "--yes", mutate=True).code == 0


def test_api_rejects_path_traversal(cli, fake):
    assert cli.run("api", "GET", "/users/../config").code == 2

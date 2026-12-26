"""The publishing check has to find planted problems. Samples are built from parts, so that this file passes the check."""
import json
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_publish as check

NAME = "zorblat"          # invented user name
HOME = "C:" + "\\Users\\" + NAME
MAIL = "someone" + "@" + "mail.co.uk"
KEY = "ghp" + "_" + "a1B2" * 9


def problems(text, names=frozenset({NAME})):
    return {problem for problem, _ in check.check_line(text, names)}


@pytest.mark.parametrize("text, expected", [
    (HOME + "\\work", {"user name", "local path"}),
    (json.dumps(HOME + "\\work"), {"user name", "local path"}),
    ("file:///C:" + "/Users/" + NAME, {"user name", "local path"}),
    ("C%3A" + "%5CUsers%5C" + NAME, {"user name", "local path"}),
    (json.dumps("first line\n" + NAME.upper()), {"user name"}),
    ("C--Users-" + NAME + "-Desktop", {"user name"}),
    ("/home" + "/ann/project", {"local path"}),
    ("D:" + "/work/file.csv", {"local path"}),
    (MAIL, {"email"}),
    (KEY, {"key or token"}),
    ("-----BEGIN " + "PRIVATE KEY-----", {"key or token"}),
    ("api_key" + ' = "abcd1234efgh5678ijkl"', {"key or token"}),
    ("https://ann" + ":pass1" + "@host.org/x", {"key or token"}),
])
def test_problems_are_found(text, expected):
    assert expected <= problems(text)


@pytest.mark.parametrize("text", [
    "https://data.elexon.co.uk/bmrs/api/v1", "uses: actions/checkout@v5", "@pytest.mark.skipif", "name@example.com",
    "from 09:15/09:50 on", "data/raw/prices.parquet", "zorblatt and azorblat", "token = tokens[0]", "C:\\path\\to\\project",
    "a / b", "chart@2x.png",
])
def test_ordinary_text_is_left_alone(text):
    assert problems(text) == set()


def test_keys_are_not_repeated_in_the_report():
    assert all(KEY not in text for _, text in check.check_line(KEY, set()))


def plant(root):
    (root / ".gitignore").write_text(".venv/\n/data/\n")
    for folder in ("data", ".venv", "notebooks", "sub/data", "sub/__pycache__"):
        (root / folder).mkdir(parents=True)
        (root / folder / "note.txt").write_text("one\ntwo " + MAIL)
    return root


def test_skipped_folders_and_line_numbers(tmp_path):
    hits = check.scan(plant(tmp_path), {NAME})
    assert [hit[:3] for hit in hits] == [("notebooks/note.txt", 2, "email"), ("sub/data/note.txt", 2, "email")]


def test_private_notes_are_not_read_but_must_be_ignored(tmp_path):
    (tmp_path / "private").mkdir()
    (tmp_path / "private" / "notes.md").write_text(MAIL)
    assert [hit[2:] for hit in check.scan(tmp_path, set())] == [("not ignored", "private/ is not listed")]
    (tmp_path / ".gitignore").write_text("private/\n")
    assert check.scan(tmp_path, set()) == []


def test_a_skipped_folder_must_be_in_gitignore(tmp_path):
    (plant(tmp_path) / ".gitignore").write_text("data/*\n!data/keep.csv\n")
    assert [hit[1:3] for hit in check.scan(tmp_path, set()) if hit[0] == ".gitignore"] == [
        (None, "not ignored"), (2, "not ignored")]


def test_notebook_outputs_give_the_line(tmp_path):
    output = {"output_type": "error", "traceback": ["\x1b[32m" + HOME + "\\x.py\x1b[0m\nboom"]}
    text = json.dumps({"cells": [{"cell_type": "code", "outputs": [output]}]}, indent=1)
    (tmp_path / "n.ipynb").write_text(text)
    line = next(i for i, row in enumerate(text.split("\n"), 1) if NAME in row)
    assert {hit[:3] for hit in check.scan(tmp_path, {NAME})} == {
        ("n.ipynb", line, "user name"), ("n.ipynb", line, "local path")}


def test_power_bi_file_is_opened(tmp_path):
    with zipfile.ZipFile(tmp_path / "r.pbix", "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("Report/Layout", json.dumps({"source": HOME}).encode("utf-16-le"))
        archive.writestr("DataModel", b"\0\1\2")
    assert {hit[::2] for hit in check.scan(tmp_path, {NAME})} == {
        ("r.pbix!Report/Layout", "user name"), ("r.pbix!Report/Layout", "local path"),
        ("r.pbix!DataModel", "cannot look inside")}


def test_binary_large_and_secret_files(tmp_path):
    (tmp_path / "a.png").write_bytes(b"\x89PNG\0\0Author\0" + NAME.encode() + b"\0\1")
    (tmp_path / "b.txt").write_text("x" * 20_000)
    (tmp_path / ".env").write_text("A=1")
    (tmp_path / "c.parquet").write_bytes(b"PAR1")
    assert {hit[::2] for hit in check.scan(tmp_path, {NAME}, max_mb=0.01)} == {
        ("a.png", "user name"), ("b.txt", "large file"), (".env", "key or token"), ("c.parquet", "cannot look inside")}


def test_exit_code_and_user_name_from_the_environment(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("USERNAME", NAME)
    monkeypatch.setattr(sys, "argv", ["check_publish.py", str(tmp_path)])
    assert check.main() == 0
    (tmp_path / "a.md").write_text("ok\nby " + NAME)
    assert check.main() == 1
    assert "a.md:2: user name" in capsys.readouterr().out


def test_general_user_names_are_not_searched_for(monkeypatch):
    for variable in ("USERNAME", "USER", "LOGNAME", "LNAME"):
        monkeypatch.setenv(variable, "runner")
    monkeypatch.setattr(check.Path, "home", lambda: Path("runner"))
    assert check.user_names() == set()

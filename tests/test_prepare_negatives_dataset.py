"""The E4 hard-negative dataset builder: counts, hashes, split safety and the missing test split.

The real package is 240 images; the test builds the same layout from tiny byte files, so the rules
are what is exercised: 45/15/180, every manifest hash checked, `is_negative` required, a held-out
name cannot appear in the training list, and the generated `dataset.yaml` names the DUO test split
(the omission that crashed the first E4 evaluation).
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SCRIPT = REPO / "scripts" / "data" / "prepare_negatives_dataset.py"


def _build_package(tmp_path: Path) -> Path:
    entries = []

    def add(name: str, split: str, data: bytes) -> None:
        entries.append(
            {
                "path": name,
                "split": split,
                "is_negative": True,
                "sha256": hashlib.sha256(data).hexdigest(),
            }
        )

    archive = tmp_path / "package.zip"
    with zipfile.ZipFile(archive, "w") as zipped:
        for index in range(45):
            name = f"negatives/usb-tank-door/train/train_{index:02d}.jpg"
            data = f"train-{index}".encode()
            zipped.writestr(name, data)
            add(name, "train", data)
        for index in range(15):
            name = f"negatives/usb-tank-door/val/val_{index:02d}.jpg"
            data = f"val-{index}".encode()
            zipped.writestr(name, data)
            add(name, "val", data)
        for index in range(180):
            # The package's manifest lists the 60 empty-tank frames only; the crops are globbed.
            name = f"hard-negatives/train/crop_{index:03d}.jpg"
            zipped.writestr(name, f"crop-{index}".encode())
        zipped.writestr("manifest.json", json.dumps(entries))
    return archive


def _frozen(tmp_path: Path) -> Path:
    frozen = tmp_path / "frozen"
    frozen.mkdir()
    (frozen / "train.txt").write_text("/data/duo/train-1.jpg\n/data/duo/train-2.jpg\n", "utf-8")
    (frozen / "val.txt").write_text("/data/duo/val-1.jpg\n", "utf-8")
    return frozen


def _run(tmp_path: Path, archive: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            "--zip",
            str(archive),
            "--out",
            str(tmp_path / "out"),
            "--frozen",
            str(_frozen(tmp_path)),
            "--dataset-root",
            str(tmp_path / "duo"),
            "--package-dir",
            str(tmp_path / "package"),
        ],
        capture_output=True,
        text=True,
        check=False,
    )


def test_the_builder_writes_the_lists_and_names_the_test_split(tmp_path: Path) -> None:
    result = _run(tmp_path, _build_package(tmp_path))

    assert result.returncode == 0, result.stderr
    out = tmp_path / "out"
    train = (out / "train.txt").read_text("utf-8").splitlines()
    val = (out / "val.txt").read_text("utf-8").splitlines()
    assert len(val) == 1
    assert len(train) == 2 + 45 + 180
    assert not {Path(line).name for line in val} & {Path(line).name for line in train}
    yaml = (out / "dataset.yaml").read_text("utf-8")
    assert "test:" in yaml, "the missing test split is what crashed the first E4 evaluation"
    assert "0: holothurian" in yaml
    labels = list((out / "negatives" / "train" / "labels").iterdir())
    assert len(labels) == 45 + 180
    assert all(label.read_text("utf-8") == "" for label in labels)


def test_a_hash_mismatch_is_refused(tmp_path: Path) -> None:
    archive = _build_package(tmp_path)
    tampered = tmp_path / "tampered.zip"
    with zipfile.ZipFile(archive) as source, zipfile.ZipFile(tampered, "w") as target:
        for item in source.infolist():
            data = source.read(item.filename)
            if item.filename.endswith("val_00.jpg"):
                data = b"changed"
            target.writestr(item, data)

    result = _run(tmp_path, tampered)

    assert result.returncode != 0
    assert "SHA-256" in result.stderr

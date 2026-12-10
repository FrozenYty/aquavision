"""Same-frame comparison (P4-10, FR-M6-03): two versions, one frame, both box sets.

`POST /api/compare/frames/{frame_id}` runs the online baseline the process loaded and one registered
improved version on the same stored frame. No torch is needed: the baseline is a fake detector on
`app.state.detector`, exactly as `test_api_skeleton.py` and `test_model_activation.py` do, and the
improved version is produced by the loader seam `app.state.model_loader` that `main.py` fills with
`app.detector.load_version`. The tests hold the claims PLAN.md makes for the task:

- both detectors are called once each on the same frame, and the reply carries both version names,
  both box lists and both per-class counts in the one envelope;
- a version that is missing, ambiguous or cannot load is refused with the project's error code and an
  actionable message - never a comparison that silently ran one model;
- the result-detail page holds two canvases with the two version names and counts, and the mock
  answers the same route for the prototype.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
from app.config import get_settings
from app.db import Base, engine_from_dsn
from app.models import MediaAsset, ModelVersion, SysUser
from app.security import hash_password
from app.seed import seed_species
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parent.parent.parent
API_JS = ROOT / "web" / "static" / "js" / "api.js"
MOCK_JS = ROOT / "web" / "static" / "mock" / "index.js"
RESULT_PAGE = ROOT / "web" / "templates" / "result-detail.html"
CONTRACT = ROOT / "docs" / "spec" / "api-contract-en.md"

NODE = shutil.which("node")
if NODE is None and os.environ.get("CI"):
    pytest.fail("Node is required in CI to run tests/api/test_compare_frames.py", pytrace=False)
needs_node = pytest.mark.skipif(NODE is None, reason="Node is not installed")

FRAME_ID = "20261112T100000-0000"
ANOTHER_FRAME = "20261112T100000-0001"

#: Two sets that share a class and differ in the other, so a mixed-up response is visible.
BASELINE_BOXES = [
    {"class_code": "holothurian", "confidence": 0.91, "x": 0.10, "y": 0.12, "w": 0.20, "h": 0.18},
    {"class_code": "chlamys", "confidence": 0.62, "x": 0.40, "y": 0.44, "w": 0.10, "h": 0.12},
]
IMPROVED_BOXES = [
    {"class_code": "holothurian", "confidence": 0.95, "x": 0.10, "y": 0.12, "w": 0.20, "h": 0.18},
    {"class_code": "asterias", "confidence": 0.58, "x": 0.70, "y": 0.20, "w": 0.12, "h": 0.10},
]


class FakeDetector:
    """The detector's contract without a weight file, plus what it was asked to look at."""

    def __init__(self, model_id: int, version_name: str, boxes: list[dict]):
        self.model_version_id = model_id
        self.version_name = version_name
        self.boxes = boxes
        self.calls = 0
        self.seen: list[tuple[int, str, str]] = []

    def predict(self, asset, conf_thr=0.5, iou_thr=0.45, max_det=100):
        self.calls += 1
        self.seen.append((asset.asset_id, asset.frame_id, asset.file_path))
        return [dict(box) for box in self.boxes]

    def __call__(self, asset):
        return self.predict(asset)


class Loader:
    """The injected `app.state.model_loader`: answers by model id, and records every request."""

    def __init__(self, detectors: dict[int, FakeDetector]):
        self.detectors = detectors
        self.failures: dict[int, str] = {}
        self.calls: list[int] = []

    def __call__(self, _session_factory, _settings, model_id: int):
        self.calls.append(model_id)
        if model_id in self.failures:
            return None, self.failures[model_id]
        detector = self.detectors.get(model_id)
        if detector is None:
            return None, f"模型版本 {model_id} 不存在"
        return detector, None


def _version(session, name: str, **columns) -> ModelVersion:
    row = ModelVersion(
        version_name=name,
        weight_path=f"models/{name}/best.pt",
        labels_path=f"models/{name}/labels.txt",
        dataset_ref="DUO-85:15-subset-1800",
        **columns,
    )
    session.add(row)
    session.flush()
    return row


@pytest.fixture
def rig(tmp_path, monkeypatch):
    """An app with four roles, two frames, and two versions: one online baseline, one improved."""
    monkeypatch.setenv("DB_DSN", f"sqlite:///{(tmp_path / 'compare.db').as_posix()}")
    monkeypatch.setenv("AV_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("AV_WORKER_ENABLED", "0")
    get_settings.cache_clear()

    from app.main import create_app

    app = create_app()
    engine = engine_from_dsn(f"sqlite:///{(tmp_path / 'compare.db').as_posix()}")
    app.state.engine = engine
    app.state.session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    Base.metadata.create_all(engine)

    factory = app.state.session_factory
    with factory() as session:
        seed_species(session)
        for role in ("admin", "algo", "analyst", "observer"):
            hashed, salt = hash_password("password123")
            session.add(
                SysUser(
                    username=role,
                    password_hash=hashed,
                    salt=salt,
                    role_code=role,
                    real_name=role,
                    status=1,
                    fail_count=0,
                )
            )
        now = datetime.now(UTC).replace(tzinfo=None)
        for index, frame_id in enumerate((FRAME_ID, ANOTHER_FRAME)):
            session.add(
                MediaAsset(
                    frame_id=frame_id,
                    session_id="s-compare",
                    point_code="A3",
                    file_path=f"frames/{index:04d}.jpg",
                    file_size=1024 + index,
                    file_hash=f"{index:064d}",
                    captured_at=now,
                    width=640,
                    height=480,
                    quality_score=80,
                    quality_flag=0,
                    is_retake=0,
                )
            )
        baseline = _version(
            session, "v8n-E0-baseline", status=1, is_online=1, map50=0.77, map50_95=0.56, fps=42.0
        )
        improved = _version(
            session, "v8n-E1-improved", status=0, is_online=0, map50=0.83, map50_95=0.61, fps=39.0
        )
        session.commit()
        ids = {"baseline": baseline.model_id, "improved": improved.model_id}

    fake_baseline = FakeDetector(ids["baseline"], "v8n-E0-baseline", BASELINE_BOXES)
    fake_improved = FakeDetector(ids["improved"], "v8n-E1-improved", IMPROVED_BOXES)
    loader = Loader({ids["baseline"]: fake_baseline, ids["improved"]: fake_improved})

    with TestClient(app, client=("127.0.0.1", 50000)) as client:
        # The lifespan ran here; replace what it could not load with the doubles.
        client.app.state.detector = fake_baseline
        client.app.state.model_loader = loader
        yield client, factory, ids, fake_baseline, fake_improved, loader
    get_settings.cache_clear()


def sign_in(client: TestClient, role: str = "admin") -> dict[str, str]:
    response = client.post("/api/auth/login", json={"username": role, "password": "password123"})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['data']['token']}"}


def compare(client: TestClient, headers: dict[str, str], frame_id: str = FRAME_ID, body=None):
    return client.post(f"/api/compare/frames/{frame_id}", json=body, headers=headers)


def test_both_detectors_run_once_on_the_same_stored_frame(rig):
    client, _factory, ids, baseline, improved, loader = rig
    data = compare(client, sign_in(client), body={"improved_model_id": ids["improved"]}).json()[
        "data"
    ]

    assert baseline.calls == 1 and improved.calls == 1
    assert baseline.seen == improved.seen, "both models ran on the same decoded frame"
    assert baseline.seen[0][1:] == (FRAME_ID, "frames/0000.jpg")
    assert loader.calls == [ids["improved"]]

    assert data["frame_id"] == FRAME_ID
    assert data["conf_threshold"] == 0.5
    assert data["baseline"]["version_name"] == "v8n-E0-baseline"
    assert data["improved"]["version_name"] == "v8n-E1-improved"
    assert [box["class_code"] for box in data["baseline"]["boxes"]] == ["holothurian", "chlamys"]
    assert [box["class_code"] for box in data["improved"]["boxes"]] == ["holothurian", "asterias"]
    assert data["baseline"]["counts"] == {"holothurian": 1, "chlamys": 1}
    assert data["improved"]["counts"] == {"holothurian": 1, "asterias": 1}
    assert data["baseline"]["map50"] == pytest.approx(0.77)
    assert data["improved"]["fps"] == pytest.approx(39.0)
    for side in ("baseline", "improved"):
        assert isinstance(data[side]["latency_ms"], int)
        assert data[side]["latency_ms"] >= 0
        assert "object_id" not in data[side]["boxes"][0], "a compared box was never stored"


def test_the_improved_version_may_be_omitted_only_when_one_candidate_exists(rig):
    client, factory, ids, baseline, improved, _loader = rig
    admin = sign_in(client)

    chosen = compare(client, admin).json()
    assert chosen["code"] == 0, chosen
    assert chosen["data"]["improved"]["version_name"] == "v8n-E1-improved"

    with factory() as session:
        _version(session, "v8n-E2-other", status=0, is_online=0)
        session.commit()

    before = (baseline.calls, improved.calls)
    ambiguous = compare(client, admin)
    body = ambiguous.json()
    assert ambiguous.status_code == 400
    assert body["code"] == 40002
    assert body["data"] is None
    assert "improved_model_id" in body["message"]
    assert "v8n-E1-improved" in body["message"] and "v8n-E2-other" in body["message"]
    assert (baseline.calls, improved.calls) == before, "an ambiguous request ran no model"


def test_a_version_that_is_unknown_or_the_baseline_is_refused_without_running(rig):
    client, _factory, ids, baseline, improved, loader = rig
    admin = sign_in(client)

    unknown = compare(client, admin, body={"improved_model_id": 999999})
    assert unknown.status_code == 404
    assert unknown.json()["code"] == 40401
    assert "999999" in unknown.json()["message"]

    same = compare(client, admin, body={"improved_model_id": ids["baseline"]})
    assert same.status_code == 400
    assert same.json()["code"] == 40002
    assert "必须与基线不同" in same.json()["message"]

    assert baseline.calls == 0 and improved.calls == 0
    assert loader.calls == []


def test_a_version_that_cannot_load_is_501_and_nothing_ran(rig):
    client, _factory, ids, baseline, improved, loader = rig
    admin = sign_in(client)
    loader.failures[ids["improved"]] = (
        "模型版本 v8n-E1-improved 的权重文件不存在：models/v8n-E1-improved/best.pt"
    )

    response = compare(client, admin, body={"improved_model_id": ids["improved"]})
    assert response.status_code == 501
    body = response.json()
    assert body["code"] == 50100
    assert body["data"] is None
    assert "权重文件不存在" in body["message"]
    assert baseline.calls == 0 and improved.calls == 0


def test_no_loaded_baseline_is_501_with_the_startup_reason(rig):
    client, _factory, ids, _baseline, _improved, loader = rig
    client.app.state.detector = None
    client.app.state.detector_error = "没有在线模型版本：请先注册权重并把它设为在线"

    response = compare(client, sign_in(client), body={"improved_model_id": ids["improved"]})
    assert response.status_code == 501
    body = response.json()
    assert body["code"] == 50100
    assert "没有在线模型版本" in body["message"]
    assert loader.calls == [], "no improved version is loaded when the baseline is absent"


def test_a_frame_that_never_came_through_capture_is_404(rig):
    client, _factory, ids, baseline, _improved, loader = rig
    response = compare(
        client,
        sign_in(client),
        frame_id="20261112T100000-9999",
        body={"improved_model_id": ids["improved"]},
    )
    assert response.status_code == 404
    assert response.json()["code"] == 40401
    assert baseline.calls == 0 and loader.calls == []


def test_every_signed_in_role_may_compare_and_an_anonymous_call_is_401(rig):
    client, _factory, ids, _baseline, _improved, _loader = rig
    for role in ("observer", "analyst", "algo", "admin"):
        response = compare(
            client, sign_in(client, role), body={"improved_model_id": ids["improved"]}
        )
        assert response.status_code == 200, f"{role}: {response.text}"

    anonymous = compare(client, {}, body={"improved_model_id": ids["improved"]})
    assert anonymous.status_code == 401
    assert anonymous.json()["code"] == 40102


def test_the_loader_seam_validates_a_registered_version(tmp_path, monkeypatch):
    """`load_version` is the production path behind the injected seam: same checks as `load_online`."""
    from app import detector
    from app.config import Settings
    from app.seed import SPECIES_SEED

    engine = engine_from_dsn(f"sqlite:///{(tmp_path / 'loader.db').as_posix()}")
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    with factory() as session:
        seed_species(session)
        loadable = _version(session, "v8n-E1-loadable", status=0, is_online=0)
        loadable.weight_path = "README.md"  # a file that exists; the fake detector never reads it
        unreadable = _version(session, "v8n-E1-unreadable", status=0, is_online=0)
        unreadable.weight_path = "models/does-not-exist/best.pt"
        session.commit()
        loadable_id, unreadable_id = loadable.model_id, unreadable.model_id

    class RecordingDetector:
        def __init__(
            self, weights, *, model_version_id, version_name, data_dir, device=None, imgsz=640
        ):
            self.model_version_id = model_version_id
            self.version_name = version_name
            self.class_names = [str(row["class_code"]) for row in SPECIES_SEED]

    monkeypatch.setattr(detector, "Detector", RecordingDetector)
    settings = Settings(data_dir=str(tmp_path / "data"))

    found, reason = detector.load_version(factory, settings, loadable_id)
    assert found is not None, reason
    assert (found.model_version_id, found.version_name) == (loadable_id, "v8n-E1-loadable")

    missing, reason = detector.load_version(factory, settings, 999999)
    assert missing is None and "不存在" in reason

    unreadable_detector, reason = detector.load_version(factory, settings, unreadable_id)
    assert unreadable_detector is None and "权重文件不存在" in reason


# ---- The page and the contract ------------------------------------------------------------------


def test_the_result_page_holds_two_canvases_with_both_versions_and_counts():
    html = RESULT_PAGE.read_text(encoding="utf-8")
    for element in (
        'id="compare-model"',
        'id="btn-compare"',
        'id="compare-baseline"',
        'id="compare-improved"',
        'id="compare-baseline-name"',
        'id="compare-improved-name"',
        'id="compare-baseline-counts"',
        'id="compare-improved-counts"',
    ):
        assert element in html, f"result-detail.html lacks {element}"
    assert "api.compareFrame(" in html
    assert "api.listModels(" in html, "the picker reuses the existing models route"
    assert "stageHtml(" in html
    assert "同一帧" in html


def test_the_client_and_the_contract_name_the_same_request():
    api = API_JS.read_text(encoding="utf-8")
    assert "export const compareFrame" in api
    assert "/compare/frames/${frameId}" in api
    assert "improved_model_id" in api

    contract = CONTRACT.read_text(encoding="utf-8")
    assert "### Compare (baseline vs improved)" in contract, "the contract has no Compare section"
    body = contract.split("### Compare (baseline vs improved)", 1)[1].split("\n### ", 1)[0]
    assert "improved_model_id" in body
    assert '"baseline"' in body and '"improved"' in body
    assert "version_name" in body


# ---- The prototype ------------------------------------------------------------------------------


def run_js(source: str):
    out = subprocess.run(
        [NODE, "--input-type=module", "-e", source],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
        timeout=60,
    )
    return json.loads(out.stdout)


def mock(body: str):
    return run_js(f"import {{ handle }} from {json.dumps(MOCK_JS.as_uri())};" + body)


@needs_node
def test_the_mock_answers_the_compare_route_with_two_sides():
    out = mock("""
const models = (await handle("GET", "/models", {})).data;
const online = models.items.find((m) => m.is_online);
const improved = models.items.find((m) => !m.is_online);
const frame = (await handle("GET", "/frames", { query: { page: 1, size: 1 } })).data.items[0];
const named = await handle("POST", `/compare/frames/${frame.frame_id}`, {
  body: { improved_model_id: improved.model_id },
});
const ambiguous = await handle("POST", `/compare/frames/${frame.frame_id}`, { body: {} });
const missing = await handle("POST", `/compare/frames/${frame.frame_id}`, {
  body: { improved_model_id: 999999 },
});
console.log(JSON.stringify({ online, improved: improved.version_name, named, ambiguous, missing }));
""")
    assert out["named"]["code"] == 0, out["named"]
    data = out["named"]["data"]
    assert data["baseline"]["version_name"] == out["online"]["version_name"]
    assert data["improved"]["version_name"] == out["improved"]
    assert isinstance(data["baseline"]["boxes"], list)
    assert isinstance(data["improved"]["boxes"], list)
    assert isinstance(data["baseline"]["counts"], dict)
    assert all("object_id" not in box for box in data["improved"]["boxes"])

    assert out["ambiguous"]["code"] == 40002
    assert "improved_model_id" in out["ambiguous"]["message"]
    assert out["missing"]["code"] == 40401

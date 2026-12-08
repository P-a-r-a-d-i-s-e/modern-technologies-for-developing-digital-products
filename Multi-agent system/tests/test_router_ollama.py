from pathlib import Path
from unittest.mock import patch

import pytest

from incident_analyst.config import Settings
from incident_analyst.models.router import ModelResponseError, ModelRouter

PROJECT_ROOT = Path(__file__).resolve().parents[1]


class _FakeResp:
    def __init__(self, status_code: int, payload: dict) -> None:
        self.status_code = status_code
        self._payload = payload

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            import httpx

            raise httpx.HTTPStatusError("err", request=None, response=self)

    def json(self) -> dict:
        return self._payload


def test_router_qwen_sets_think_false_and_falls_back_on_400() -> None:
    settings = Settings(project_root=PROJECT_ROOT)
    router = ModelRouter(settings)
    seen_bodies: list[dict] = []

    class FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def post(self, url: str, json: dict):
            seen_bodies.append(dict(json))
            if len(seen_bodies) == 1:
                return _FakeResp(400, {"error": "unsupported think"})
            return _FakeResp(
                200,
                {
                    "message": {"content": '{"summary": "ok"}'},
                    "prompt_eval_count": 42,
                    "eval_count": 12,
                },
            )

    with patch("incident_analyst.models.router.httpx.Client", FakeClient):
        parsed, usage = router.generate_json(
            role="investigator",
            system_prompt="sys",
            user_prompt="usr",
            offline_mock=False,
            response_schema={"type": "object"},
        )

    assert parsed == {"summary": "ok"}
    assert usage.total_tokens == 54
    assert seen_bodies[0].get("think") is False
    assert isinstance(seen_bodies[0].get("format"), dict)
    assert "think" not in seen_bodies[1]
    assert seen_bodies[1]["format"] == "json"


def test_router_invalid_json_raises_model_response_error() -> None:
    settings = Settings(project_root=PROJECT_ROOT, model_max_retries=0)
    router = ModelRouter(settings)

    class FakeBadJsonClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args) -> None:
            return None

        def post(self, url: str, json: dict):
            return _FakeResp(200, {"message": {"content": "not json at all"}})

    with patch("incident_analyst.models.router.httpx.Client", FakeBadJsonClient):
        with pytest.raises(ModelResponseError):
            router.generate_json(
                role="verifier",
                system_prompt="sys",
                user_prompt="usr",
                offline_mock=False,
            )

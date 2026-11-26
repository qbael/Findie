import json
from pathlib import Path

import pytest

from backend.app.features.items.schema import CreateItemRequest
from backend.app.features.claims.schema import CreateClaimRequest, DecisionRequest
from backend.app.features.custody.schema import ReturnItemRequest
from backend.app.shared.recovery import request_hash

MODELS = {
    value.__name__: value
    for value in (
        CreateItemRequest,
        CreateClaimRequest,
        DecisionRequest,
        ReturnItemRequest,
    )
}
FIXTURES = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "dotnet_request_hashes.json").read_text()
)


@pytest.mark.parametrize("fixture", FIXTURES)
def test_net_idempotency_hash(fixture):
    request = MODELS[fixture["model"]].model_validate(fixture["request"])
    assert request_hash(fixture["operation"], request) == fixture["sha256"]

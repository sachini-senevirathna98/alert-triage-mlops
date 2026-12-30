"""Only approved versions may be deployed, and only tested ones go live."""
import io
import json
from unittest.mock import MagicMock

import deploy_model
import pytest
from registry import find_approved

ITEMS = [{"version": 1, "status": "Approved"}, {"version": 2, "status": "Approved"},
         {"version": 3, "status": "PendingManualApproval"}]


def test_newest_approved_version_is_chosen():
    assert find_approved(ITEMS)["version"] == 2


def test_rollback_to_an_older_approved_version():
    assert find_approved(ITEMS, 1)["version"] == 1


def test_unapproved_version_is_refused():
    with pytest.raises(SystemExit, match="not Approved"):
        find_approved(ITEMS, 3)


def deploy(monkeypatch, tmp_path, good):
    client = MagicMock()
    client.publish_version.return_value = {"Version": "8"}
    client.get_alias.return_value = {"FunctionVersion": "7"}
    client.get_function_configuration.return_value = {"Environment": {"Variables": {
        "MODEL_VERSION": "2", "MODEL_SHA256": "abc", "MODEL_URI": "s3://b/m"}}}

    def invoke(Payload, **kwargs):
        actionable = json.loads(Payload)["batch_window"] == 0
        answer = {"actionable": actionable if good else False, "model_version": 2}
        return {"Payload": io.BytesIO(json.dumps(answer).encode())}

    client.invoke.side_effect = invoke
    item = {"version": 2, "status": "Approved", "approved_by": "me", "model_sha256": "abc",
            "model_uri": "s3://b/m", "image_uri": "image:1"}
    monkeypatch.setattr(deploy_model, "all_versions", lambda: [item])
    monkeypatch.setattr(deploy_model.boto3, "client", lambda name, **k: client)
    monkeypatch.setattr("sys.argv", ["deploy_model.py"])
    monkeypatch.chdir(tmp_path)
    return client


def test_tested_version_goes_live(monkeypatch, tmp_path):
    client = deploy(monkeypatch, tmp_path, good=True)
    deploy_model.main()
    assert client.update_alias.call_args.kwargs["FunctionVersion"] == "8"


def test_bad_version_never_goes_live(monkeypatch, tmp_path):
    client = deploy(monkeypatch, tmp_path, good=False)
    with pytest.raises(SystemExit, match="live version was not changed"):
        deploy_model.main()
    client.update_alias.assert_not_called()

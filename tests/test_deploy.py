"""Only approved versions may be deployed."""
from unittest.mock import MagicMock

import pytest
from deploy_model import find_package


def registry():
    sm = MagicMock()
    sm.get_paginator.return_value.paginate.return_value = [{"ModelPackageSummaryList": [
        {"ModelPackageVersion": 3, "ModelApprovalStatus": "PendingManualApproval"},
        {"ModelPackageVersion": 2, "ModelApprovalStatus": "Approved"},
        {"ModelPackageVersion": 1, "ModelApprovalStatus": "Approved"}]}]
    return sm


def test_newest_approved_version_is_chosen():
    assert find_package(registry())["ModelPackageVersion"] == 2


def test_rollback_to_an_older_approved_version():
    assert find_package(registry(), 1)["ModelPackageVersion"] == 1


def test_unapproved_version_is_refused():
    with pytest.raises(SystemExit, match="not Approved"):
        find_package(registry(), 3)

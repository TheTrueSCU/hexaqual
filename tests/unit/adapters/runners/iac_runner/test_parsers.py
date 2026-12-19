"""Unit tests for IaC linter output parsers."""

from pathlib import Path

from hexaqual.adapters.runners.iac_runner.parsers import (
    _infer_category_from_path,
    _parse_prowler_json,
)
from hexaqual.domain.iac import IacCategory, IacSeverity, IacToolName


def test_infer_category_from_path_smoke() -> None:
    """Verify _infer_category_from_path maps extensions to categories."""
    assert _infer_category_from_path("infra/main.tf") == IacCategory.OPENTOFU
    assert _infer_category_from_path("Dockerfile") == IacCategory.DOCKER


def test_parse_prowler_json_ocsf_and_classic(tmp_path: Path) -> None:
    """Verify _parse_prowler_json parses OCSF NDJSON/array and classic JSON FAIL findings."""
    ocsf_ndjson = "\n".join(
        [
            '{"status_code":"PASS","finding_info":{"uid":"gh_ok"},"severity":"low"}',
            '{"status_code":"FAIL","finding_info":{"uid":"gh_branch_protection","title":"Branch protection missing"},"severity":"high","status_detail":"main unprotected","resources":[{"uid":"TheTrueSCU/hexaqual"}],"remediation":{"desc":"Enable required reviews"}}',
        ]
    )
    ocsf_findings = _parse_prowler_json(ocsf_ndjson, tmp_path)
    assert len(ocsf_findings) == 1
    assert ocsf_findings[0].tool == IacToolName.PROWLER
    assert ocsf_findings[0].category == IacCategory.POSTURE
    assert ocsf_findings[0].rule_id == "gh_branch_protection"
    assert ocsf_findings[0].severity == IacSeverity.HIGH
    assert ocsf_findings[0].file_path == "TheTrueSCU/hexaqual"
    assert ocsf_findings[0].remediation == "Enable required reviews"

    classic_json = (
        '[{"Status":"FAIL","CheckID":"aws_s3_public","Severity":"critical",'
        '"StatusExtended":"Bucket public","ResourceId":"arn:aws:s3:::bkt",'
        '"Remediation":{"Recommendation":{"Text":"Block public access"}}},'
        '{"Status":"PASS","CheckID":"aws_ok","Severity":"low"}]'
    )
    classic_findings = _parse_prowler_json(classic_json, tmp_path)
    assert len(classic_findings) == 1
    assert classic_findings[0].rule_id == "aws_s3_public"
    assert classic_findings[0].severity == IacSeverity.CRITICAL
    assert classic_findings[0].remediation == "Block public access"
    assert _parse_prowler_json("not-json", tmp_path) == []

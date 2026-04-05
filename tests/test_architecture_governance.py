"""Tests for architecture_governance.py — ADR registry and TDA governance."""

import pytest
from architecture_governance import (
    ArchitectureGovernanceEngine, ADRStatus, TDAStatus,
    DesignPrincipleValidator, DesignPrincipleCategory
)


@pytest.fixture
def governance():
    return ArchitectureGovernanceEngine()


@pytest.fixture
def sample_adr(governance):
    return governance.register_adr(
        "ADR-001",
        title="Adopt Event-Driven Architecture for Supply Chain",
        context="Current point-to-point integrations cause tight coupling and brittle deployments",
        decision="Adopt SNS/SQS event-driven messaging for all supply chain order events",
        consequences="Teams must implement event consumers; adds operational complexity but improves decoupling",
        author="m.padmanabhuni",
        tags=["architecture", "supply-chain", "aws", "integration"],
    )


@pytest.fixture
def compliant_tda(governance):
    return governance.create_tda(
        "TDA-001",
        project_name="Supply Chain Event Platform",
        architect="m.padmanabhuni",
        summary="Event-driven order processing with Terraform IaC, IAM least privilege, TLS encryption, autoscaling, multi-az, API Gateway REST integration",
        proposed_technologies=["SNS", "SQS", "Lambda", "API Gateway", "Terraform", "KMS", "IAM"],
        estimated_cost_gbp=45000.0,
        timeline_weeks=12,
    )


@pytest.fixture
def non_compliant_tda(governance):
    return governance.create_tda(
        "TDA-002",
        project_name="Legacy Batch Migration",
        architect="legacy.team",
        summary="FTP batch file transfer replacing real-time integration",
        proposed_technologies=["FTP", "Cron", "SQL Server"],
        estimated_cost_gbp=15000.0,
        timeline_weeks=4,
    )


class TestADRRegistry:
    def test_register_adr_in_proposed_state(self, governance, sample_adr):
        assert sample_adr.status == ADRStatus.PROPOSED
        assert sample_adr.adr_id == "ADR-001"

    def test_accept_adr(self, governance, sample_adr):
        governance.accept_adr("ADR-001")
        assert sample_adr.status == ADRStatus.ACCEPTED

    def test_accept_non_proposed_raises(self, governance, sample_adr):
        governance.accept_adr("ADR-001")
        with pytest.raises(ValueError, match="PROPOSED"):
            governance.accept_adr("ADR-001")

    def test_supersede_adr(self, governance, sample_adr):
        governance.register_adr(
            "ADR-002", "Enhanced Event Platform", "More context", "New decision", "New consequences", "author"
        )
        governance.accept_adr("ADR-001")
        governance.supersede_adr("ADR-001", "ADR-002")
        assert sample_adr.status == ADRStatus.SUPERSEDED
        assert sample_adr.superseded_by == "ADR-002"

    def test_get_adrs_by_status(self, governance, sample_adr):
        proposed = governance.get_adrs_by_status(ADRStatus.PROPOSED)
        assert len(proposed) == 1
        governance.accept_adr("ADR-001")
        accepted = governance.get_adrs_by_status(ADRStatus.ACCEPTED)
        assert len(accepted) == 1

    def test_adr_tags_stored(self, governance, sample_adr):
        assert "aws" in sample_adr.tags
        assert "supply-chain" in sample_adr.tags


class TestTDAWorkflow:
    def test_create_tda_in_draft_state(self, governance, compliant_tda):
        assert compliant_tda.status == TDAStatus.DRAFT

    def test_submit_compliant_tda_no_blockers(self, governance, compliant_tda):
        tda, blockers = governance.submit_for_review("TDA-001")
        assert tda.status == TDAStatus.SUBMITTED
        assert blockers == []

    def test_submit_non_compliant_tda_has_blockers(self, governance, non_compliant_tda):
        tda, blockers = governance.submit_for_review("TDA-002")
        assert tda.status == TDAStatus.DRAFT  # Not submitted due to blockers
        assert len(blockers) > 0

    def test_approve_tda(self, governance, compliant_tda):
        governance.submit_for_review("TDA-001")
        tda = governance.approve_tda("TDA-001", reviewer="design-authority@acme.com")
        assert tda.status == TDAStatus.APPROVED
        assert tda.reviewer == "design-authority@acme.com"

    def test_approve_with_conditions(self, governance, compliant_tda):
        governance.submit_for_review("TDA-001")
        tda = governance.approve_tda(
            "TDA-001",
            reviewer="design-authority@acme.com",
            conditions=["Must complete DR test before go-live", "PEN test required"]
        )
        assert tda.status == TDAStatus.APPROVED_WITH_CONDITIONS
        assert len(tda.conditions) == 2

    def test_reject_tda(self, governance, compliant_tda):
        governance.submit_for_review("TDA-001")
        tda = governance.get_tda("TDA-001")
        tda.start_review("reviewer@acme.com")
        tda.reject_submission("Does not meet security standards")
        assert tda.status == TDAStatus.REJECTED
        assert "security" in tda.review_notes


class TestDesignPrincipleValidator:
    def test_compliant_tech_stack_passes_all(self):
        validator = DesignPrincipleValidator()
        from architecture_governance import TDASubmission
        tda = TDASubmission(
            "T", "P", "auth",
            "Terraform IaC, IAM least privilege, TLS encryption, autoscaling, multi-az, API REST",
            ["Terraform", "IAM", "KMS", "API Gateway", "EKS", "multi-az"],
            10000, 8
        )
        results = validator.validate(tda)
        compliant = [r for r in results if r["compliant"]]
        assert len(compliant) == len(results)

    def test_missing_iac_is_non_compliant(self):
        validator = DesignPrincipleValidator()
        from architecture_governance import TDASubmission
        tda = TDASubmission(
            "T2", "P2", "auth",
            "Manual deployment, no infrastructure automation",
            ["Manual", "FTP"],
            5000, 4
        )
        results = validator.validate(tda)
        gov_check = next(r for r in results if r["principle_id"] == "GOV-01")
        assert not gov_check["compliant"]
        assert gov_check["mandatory"]

    def test_get_blockers_returns_mandatory_failures(self):
        validator = DesignPrincipleValidator()
        from architecture_governance import TDASubmission
        tda = TDASubmission(
            "T3", "P3", "auth",
            "Simple script deployment",
            ["Python", "cron"],
            2000, 2
        )
        blockers = validator.get_blockers(tda)
        assert len(blockers) > 0
        assert all(b.startswith(("SEC-", "SCL-", "REL-", "INT-", "GOV-")) for b in blockers)

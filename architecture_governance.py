"""
architecture_governance.py — Architecture Decision Records (ADRs) and
Technical Design Authority (TDA) governance validation.

Implements architecture governance patterns for enterprise solution design:
ADR lifecycle management, TDA submission workflow, and design principle enforcement.
"""

import logging
from dataclasses import dataclass, field
from typing import Optional
from enum import Enum
from datetime import datetime

logger = logging.getLogger(__name__)


class ADRStatus(Enum):
    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    SUPERSEDED = "superseded"
    DEPRECATED = "deprecated"
    REJECTED = "rejected"


class TDAStatus(Enum):
    DRAFT = "draft"
    SUBMITTED = "submitted"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    REJECTED = "rejected"
    APPROVED_WITH_CONDITIONS = "approved_with_conditions"


class DesignPrincipleCategory(Enum):
    SECURITY = "security"
    SCALABILITY = "scalability"
    RELIABILITY = "reliability"
    INTEGRATION = "integration"
    GOVERNANCE = "governance"


@dataclass
class ArchitectureDecisionRecord:
    """
    Architecture Decision Record (ADR) — captures significant technical decisions.
    Standard ADR format: context, decision, consequences.
    """
    adr_id: str
    title: str
    context: str
    decision: str
    consequences: str
    status: ADRStatus
    author: str
    created_at: datetime
    tags: list[str] = field(default_factory=list)
    superseded_by: Optional[str] = None  # ADR ID that supersedes this one
    last_updated: Optional[datetime] = None

    def supersede(self, new_adr_id: str) -> None:
        self.status = ADRStatus.SUPERSEDED
        self.superseded_by = new_adr_id
        self.last_updated = datetime.utcnow()

    def accept(self) -> None:
        if self.status != ADRStatus.PROPOSED:
            raise ValueError(f"Can only accept PROPOSED ADRs, got {self.status.value}")
        self.status = ADRStatus.ACCEPTED
        self.last_updated = datetime.utcnow()

    def reject(self) -> None:
        self.status = ADRStatus.REJECTED
        self.last_updated = datetime.utcnow()


@dataclass
class TDASubmission:
    """
    Technical Design Authority submission — formal architecture governance.
    Requires design principle compliance before approval.
    """
    submission_id: str
    project_name: str
    architect: str
    summary: str
    proposed_technologies: list[str]
    estimated_cost_gbp: float
    timeline_weeks: int
    status: TDAStatus = TDAStatus.DRAFT
    created_at: Optional[datetime] = None
    submitted_at: Optional[datetime] = None
    reviewed_at: Optional[datetime] = None
    reviewer: Optional[str] = None
    review_notes: Optional[str] = None
    conditions: list[str] = field(default_factory=list)

    def __post_init__(self):
        if not self.created_at:
            self.created_at = datetime.utcnow()

    def submit(self) -> None:
        if self.status != TDAStatus.DRAFT:
            raise ValueError(f"Can only submit DRAFT TDAs, got {self.status.value}")
        self.status = TDAStatus.SUBMITTED
        self.submitted_at = datetime.utcnow()

    def start_review(self, reviewer: str) -> None:
        if self.status != TDAStatus.SUBMITTED:
            raise ValueError(f"Can only review SUBMITTED TDAs, got {self.status.value}")
        self.status = TDAStatus.IN_REVIEW
        self.reviewer = reviewer

    def approve(self, notes: Optional[str] = None, conditions: Optional[list[str]] = None) -> None:
        if self.status != TDAStatus.IN_REVIEW:
            raise ValueError(f"Can only approve IN_REVIEW TDAs, got {self.status.value}")
        self.review_notes = notes
        self.reviewed_at = datetime.utcnow()
        if conditions:
            self.conditions = conditions
            self.status = TDAStatus.APPROVED_WITH_CONDITIONS
        else:
            self.status = TDAStatus.APPROVED

    def reject_submission(self, notes: str) -> None:
        self.status = TDAStatus.REJECTED
        self.review_notes = notes
        self.reviewed_at = datetime.utcnow()


@dataclass
class DesignPrinciple:
    principle_id: str
    name: str
    description: str
    category: DesignPrincipleCategory
    is_mandatory: bool = True


class DesignPrincipleValidator:
    """
    Validates TDA submissions against architectural design principles.
    Enforces organisation-wide standards for solution governance.
    """

    PRINCIPLES: list[DesignPrinciple] = [
        DesignPrinciple(
            "SEC-01", "Encryption at Rest and Transit",
            "All data must be encrypted at rest (AES-256) and in transit (TLS 1.2+)",
            DesignPrincipleCategory.SECURITY, is_mandatory=True
        ),
        DesignPrinciple(
            "SCL-01", "Horizontal Scalability",
            "Solutions must support horizontal scaling without architectural changes",
            DesignPrincipleCategory.SCALABILITY, is_mandatory=True
        ),
        DesignPrinciple(
            "REL-01", "No Single Point of Failure",
            "Critical paths must have redundancy — multi-AZ, circuit breakers, retries",
            DesignPrincipleCategory.RELIABILITY, is_mandatory=True
        ),
        DesignPrinciple(
            "INT-01", "API-First Integration",
            "All system integrations must expose versioned REST or event APIs",
            DesignPrincipleCategory.INTEGRATION, is_mandatory=True
        ),
        DesignPrinciple(
            "GOV-01", "IaC for All Infrastructure",
            "All cloud resources must be provisioned via Infrastructure as Code (Terraform/CloudFormation)",
            DesignPrincipleCategory.GOVERNANCE, is_mandatory=True
        ),
        DesignPrinciple(
            "SEC-02", "Least Privilege Access",
            "Service accounts and roles must have minimum required permissions",
            DesignPrincipleCategory.SECURITY, is_mandatory=True
        ),
    ]

    # Keywords in technology lists that indicate compliance with each principle
    COMPLIANCE_SIGNALS: dict[str, list[str]] = {
        "SEC-01": ["kms", "tls", "ssl", "encryption", "https", "vault", "key management"],
        "SCL-01": ["autoscaling", "kubernetes", "ecs", "lambda", "serverless", "horizontal"],
        "REL-01": ["multi-az", "circuit breaker", "retry", "redundancy", "failover", "ha"],
        "INT-01": ["rest", "api", "apim", "api gateway", "event", "kafka", "sqs", "sns"],
        "GOV-01": ["terraform", "cloudformation", "cdk", "pulumi", "iac"],
        "SEC-02": ["iam", "rbac", "least privilege", "service account", "managed identity"],
    }

    def validate(self, submission: TDASubmission) -> list[dict]:
        """
        Validate a TDA submission against design principles.
        Returns list of {principle_id, name, compliant, signal_found, mandatory} dicts.
        """
        results = []
        tech_lower = " ".join(t.lower() for t in submission.proposed_technologies)
        tech_lower += " " + submission.summary.lower()

        for principle in self.PRINCIPLES:
            signals = self.COMPLIANCE_SIGNALS.get(principle.principle_id, [])
            signal_found = next((s for s in signals if s in tech_lower), None)
            results.append({
                "principle_id": principle.principle_id,
                "name": principle.name,
                "category": principle.category.value,
                "compliant": signal_found is not None,
                "signal_found": signal_found,
                "mandatory": principle.is_mandatory,
            })

        return results

    def get_blockers(self, submission: TDASubmission) -> list[str]:
        """Return list of mandatory principle IDs that are NOT compliant."""
        results = self.validate(submission)
        return [r["principle_id"] for r in results if r["mandatory"] and not r["compliant"]]


class ArchitectureGovernanceEngine:
    """
    Enterprise architecture governance — ADR registry and TDA workflow management.
    """

    def __init__(self):
        self._adrs: dict[str, ArchitectureDecisionRecord] = {}
        self._tdas: dict[str, TDASubmission] = {}
        self._validator = DesignPrincipleValidator()

    # ── ADR Registry ──────────────────────────────────────────────────────────

    def register_adr(
        self, adr_id: str, title: str, context: str, decision: str,
        consequences: str, author: str, tags: Optional[list[str]] = None,
    ) -> ArchitectureDecisionRecord:
        adr = ArchitectureDecisionRecord(
            adr_id=adr_id, title=title, context=context,
            decision=decision, consequences=consequences,
            status=ADRStatus.PROPOSED, author=author,
            created_at=datetime.utcnow(), tags=tags or [],
        )
        self._adrs[adr_id] = adr
        logger.info(f"ADR registered: {adr_id} — {title}")
        return adr

    def accept_adr(self, adr_id: str) -> ArchitectureDecisionRecord:
        adr = self._get_adr(adr_id)
        adr.accept()
        return adr

    def supersede_adr(self, old_adr_id: str, new_adr_id: str) -> ArchitectureDecisionRecord:
        old_adr = self._get_adr(old_adr_id)
        if new_adr_id not in self._adrs:
            raise KeyError(f"New ADR {new_adr_id} not found")
        old_adr.supersede(new_adr_id)
        return old_adr

    def get_adrs_by_status(self, status: ADRStatus) -> list[ArchitectureDecisionRecord]:
        return [a for a in self._adrs.values() if a.status == status]

    # ── TDA Workflow ──────────────────────────────────────────────────────────

    def create_tda(
        self, submission_id: str, project_name: str, architect: str,
        summary: str, proposed_technologies: list[str],
        estimated_cost_gbp: float, timeline_weeks: int,
    ) -> TDASubmission:
        tda = TDASubmission(
            submission_id=submission_id,
            project_name=project_name,
            architect=architect,
            summary=summary,
            proposed_technologies=proposed_technologies,
            estimated_cost_gbp=estimated_cost_gbp,
            timeline_weeks=timeline_weeks,
        )
        self._tdas[submission_id] = tda
        return tda

    def submit_for_review(self, submission_id: str) -> tuple[TDASubmission, list[str]]:
        """Submit TDA and run principle validation. Returns (tda, blockers)."""
        tda = self._get_tda(submission_id)
        blockers = self._validator.get_blockers(tda)
        if not blockers:
            tda.submit()
            logger.info(f"TDA {submission_id} submitted for review — no blockers")
        else:
            logger.warning(
                f"TDA {submission_id} has {len(blockers)} mandatory principle violations: {blockers}"
            )
        return tda, blockers

    def validate_principles(self, submission_id: str) -> list[dict]:
        tda = self._get_tda(submission_id)
        return self._validator.validate(tda)

    def approve_tda(
        self, submission_id: str, reviewer: str,
        notes: Optional[str] = None, conditions: Optional[list[str]] = None,
    ) -> TDASubmission:
        tda = self._get_tda(submission_id)
        tda.start_review(reviewer)
        tda.approve(notes=notes, conditions=conditions)
        logger.info(f"TDA {submission_id} approved by {reviewer}")
        return tda

    def get_tda(self, submission_id: str) -> TDASubmission:
        return self._get_tda(submission_id)

    # ── Internal ─────────────────────────────────────────────────────────────

    def _get_adr(self, adr_id: str) -> ArchitectureDecisionRecord:
        adr = self._adrs.get(adr_id)
        if not adr:
            raise KeyError(f"ADR {adr_id} not found")
        return adr

    def _get_tda(self, submission_id: str) -> TDASubmission:
        tda = self._tdas.get(submission_id)
        if not tda:
            raise KeyError(f"TDA {submission_id} not found")
        return tda

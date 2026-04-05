# cathcart-solution-architect-poc

Solution Architecture POC: Event-driven supply chain order processing on AWS (SQS/SNS/Lambda patterns), Architecture Decision Records (ADRs), and Technical Design Authority (TDA) governance validation for enterprise platform design.

## What This Demonstrates

- **Event-Driven Architecture**: AWS SNS/SQS pub-sub fan-out, Lambda handler simulation, order state machine for supply chain (Created → Validated → Allocated → Dispatched)
- **Architecture Governance**: ADR lifecycle management (Proposed → Accepted → Superseded), TDA submission workflow with approval stages
- **Design Principle Enforcement**: Automated validation of TDA submissions against 6 mandatory enterprise principles (Security, Scalability, Reliability, Integration, Governance)
- **Technical Design Authority**: TDA approval workflow — draft, submit, review, approve/approve-with-conditions/reject

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│              Event-Driven Supply Chain Platform (AWS)            │
│                                                                  │
│  API Gateway → Lambda (Intake)                                   │
│       │                                                          │
│       ▼                                                          │
│  SNS Topic (supply-chain-order-events)                           │
│  ├── SQS: order-validation-queue → Lambda (Validator)            │
│  ├── SQS: inventory-allocation-queue → Lambda (Allocator)        │
│  ├── SQS: payment-processing-queue → Lambda (Payment)           │
│  ├── SQS: fulfilment-dispatch-queue → Lambda (Fulfilment)        │
│  └── SQS: finance-ledger-queue → Lambda (Finance back-office)    │
└─────────────────────────────────────────────────────────────────┘
```

## Files

- `event_driven_architecture.py` — Order pipeline, SNS topic, SQS queue, Lambda handler simulations
- `architecture_governance.py` — ADR registry, TDA workflow, design principle validator (6 principles)
- `tests/` — 30+ tests covering order pipeline, governance workflows, and principle validation

## Test Coverage

```bash
pytest tests/ -v -p no:asyncio
# 30+ tests: event pipeline, ADR lifecycle, TDA approval, design principle enforcement
```

## Architecture Governance Patterns

Demonstrates patterns used in enterprise TDA processes:
- **ADR format**: Context → Decision → Consequences (supersedable, auditable)
- **TDA workflow**: Draft → Submit (principle check) → Review → Approve/Reject
- **Design principles**: SEC-01 (encryption), SCL-01 (horizontal scale), REL-01 (no SPOF), INT-01 (API-first), GOV-01 (IaC), SEC-02 (least privilege)

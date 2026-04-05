"""
event_driven_architecture.py — Event-driven supply chain order processing simulation.

Models AWS SQS/SNS/Lambda patterns for supply chain order management:
event publishing, queue routing, order state machine, and back-office integration.
"""

import logging
from dataclasses import dataclass, field
from typing import Optional, Callable
from enum import Enum
from datetime import datetime
import uuid

logger = logging.getLogger(__name__)


class OrderStatus(Enum):
    CREATED = "created"
    VALIDATED = "validated"
    ALLOCATED = "allocated"
    DISPATCHED = "dispatched"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"
    FAILED = "failed"


class EventType(Enum):
    ORDER_CREATED = "order.created"
    ORDER_VALIDATED = "order.validated"
    INVENTORY_ALLOCATED = "inventory.allocated"
    SHIPMENT_DISPATCHED = "shipment.dispatched"
    ORDER_DELIVERED = "order.delivered"
    ORDER_CANCELLED = "order.cancelled"
    PAYMENT_PROCESSED = "payment.processed"
    PAYMENT_FAILED = "payment.failed"


@dataclass
class SupplyChainEvent:
    event_id: str
    event_type: EventType
    order_id: str
    payload: dict
    timestamp: datetime
    source_service: str
    correlation_id: Optional[str] = None

    @classmethod
    def create(
        cls, event_type: EventType, order_id: str, payload: dict,
        source_service: str, correlation_id: Optional[str] = None
    ) -> "SupplyChainEvent":
        return cls(
            event_id=str(uuid.uuid4()),
            event_type=event_type,
            order_id=order_id,
            payload=payload,
            timestamp=datetime.utcnow(),
            source_service=source_service,
            correlation_id=correlation_id or order_id,
        )


@dataclass
class Order:
    order_id: str
    customer_id: str
    items: list[dict]  # [{"sku": str, "qty": int, "price": float}]
    status: OrderStatus = OrderStatus.CREATED
    total_value: float = 0.0
    shipping_address: Optional[str] = None
    created_at: Optional[datetime] = None
    last_updated: Optional[datetime] = None
    events: list[SupplyChainEvent] = field(default_factory=list)

    def __post_init__(self):
        if self.total_value == 0.0:
            self.total_value = sum(
                i.get("qty", 0) * i.get("price", 0.0) for i in self.items
            )
        if not self.created_at:
            self.created_at = datetime.utcnow()

    def transition(self, new_status: OrderStatus, event: SupplyChainEvent) -> None:
        self.status = new_status
        self.last_updated = datetime.utcnow()
        self.events.append(event)


class MessageQueue:
    """
    Simulates AWS SQS queue — FIFO message delivery with subscriber routing.
    In production this would be an SQS Standard or FIFO queue.
    """

    def __init__(self, name: str):
        self.name = name
        self._messages: list[SupplyChainEvent] = []
        self._processed: list[SupplyChainEvent] = []

    def enqueue(self, event: SupplyChainEvent) -> None:
        self._messages.append(event)
        logger.debug(f"SQS[{self.name}]: Enqueued {event.event_type.value} for order {event.order_id}")

    def dequeue(self) -> Optional[SupplyChainEvent]:
        if self._messages:
            msg = self._messages.pop(0)
            self._processed.append(msg)
            return msg
        return None

    def peek(self) -> Optional[SupplyChainEvent]:
        return self._messages[0] if self._messages else None

    @property
    def depth(self) -> int:
        return len(self._messages)

    @property
    def processed_count(self) -> int:
        return len(self._processed)


class SNSTopic:
    """
    Simulates AWS SNS topic — fan-out publish/subscribe.
    In production: SNS publishes to multiple SQS queue subscribers.
    """

    def __init__(self, topic_name: str):
        self.topic_name = topic_name
        self._subscribers: list[MessageQueue] = []
        self._published: list[SupplyChainEvent] = []

    def subscribe(self, queue: MessageQueue) -> None:
        self._subscribers.append(queue)
        logger.debug(f"SNS[{self.topic_name}]: Queue '{queue.name}' subscribed")

    def publish(self, event: SupplyChainEvent) -> int:
        """Fan-out: deliver to all subscriber queues. Returns subscriber count."""
        self._published.append(event)
        for queue in self._subscribers:
            queue.enqueue(event)
        logger.info(
            f"SNS[{self.topic_name}]: Published {event.event_type.value} "
            f"→ {len(self._subscribers)} subscribers"
        )
        return len(self._subscribers)

    @property
    def published_count(self) -> int:
        return len(self._published)


class LambdaHandler:
    """
    Simulates an AWS Lambda function — processes SQS messages.
    In production: triggered by SQS event source mapping.
    """

    def __init__(self, name: str, handler_fn: Callable[[SupplyChainEvent], bool]):
        self.name = name
        self._handler_fn = handler_fn
        self.invocations: int = 0
        self.failures: int = 0

    def invoke(self, event: SupplyChainEvent) -> bool:
        self.invocations += 1
        try:
            result = self._handler_fn(event)
            logger.debug(f"Lambda[{self.name}]: Processed {event.event_type.value} → {'OK' if result else 'FAIL'}")
            return result
        except Exception as e:
            self.failures += 1
            logger.error(f"Lambda[{self.name}]: Error processing {event.event_id}: {e}")
            return False


class OrderProcessingPipeline:
    """
    Event-driven supply chain order processing pipeline.

    Simulates AWS architecture:
    - API Gateway → Lambda (order intake)
    - SNS topic (order events fan-out)
    - SQS queues (validation, inventory, payment, fulfilment services)
    - Lambda processors per queue (service handlers)
    """

    def __init__(self):
        self._orders: dict[str, Order] = {}
        self._sns_topic = SNSTopic("supply-chain-order-events")

        # SQS queues — one per downstream service
        self.validation_queue = MessageQueue("order-validation-queue")
        self.inventory_queue = MessageQueue("inventory-allocation-queue")
        self.payment_queue = MessageQueue("payment-processing-queue")
        self.fulfilment_queue = MessageQueue("fulfilment-dispatch-queue")
        self.finance_queue = MessageQueue("finance-ledger-queue")

        # Subscribe all queues to SNS
        for q in [self.validation_queue, self.inventory_queue, self.payment_queue,
                  self.fulfilment_queue, self.finance_queue]:
            self._sns_topic.subscribe(q)

        # Lambda handlers
        self._validation_lambda = LambdaHandler(
            "order-validator", self._handle_validation
        )
        self._inventory_lambda = LambdaHandler(
            "inventory-allocator", self._handle_inventory
        )
        self._payment_lambda = LambdaHandler(
            "payment-processor", self._handle_payment
        )
        self._fulfilment_lambda = LambdaHandler(
            "fulfilment-dispatcher", self._handle_fulfilment
        )

    # ── Order Intake (API Gateway → Lambda) ──────────────────────────────────

    def submit_order(self, customer_id: str, items: list[dict],
                     shipping_address: str) -> Order:
        """Simulate API Gateway → Lambda order intake."""
        order_id = f"ORD-{str(uuid.uuid4())[:8].upper()}"
        order = Order(
            order_id=order_id,
            customer_id=customer_id,
            items=items,
            shipping_address=shipping_address,
        )
        self._orders[order_id] = order

        event = SupplyChainEvent.create(
            EventType.ORDER_CREATED, order_id,
            {"customer_id": customer_id, "item_count": len(items), "total": order.total_value},
            "api-gateway",
        )
        order.transition(OrderStatus.CREATED, event)
        self._sns_topic.publish(event)
        logger.info(f"PIPELINE: Order {order_id} submitted (£{order.total_value:.2f})")
        return order

    # ── Process Pipeline ──────────────────────────────────────────────────────

    def _drain_for_type(self, queue: MessageQueue, event_type: EventType) -> Optional[SupplyChainEvent]:
        """Drain queue until target event type found (simulates SQS filter policy)."""
        while True:
            event = queue.dequeue()
            if event is None:
                return None
            if event.event_type == event_type:
                return event

    def process_validation(self) -> bool:
        event = self._drain_for_type(self.validation_queue, EventType.ORDER_CREATED)
        if event:
            return self._validation_lambda.invoke(event)
        return False

    def process_inventory(self) -> bool:
        event = self._drain_for_type(self.inventory_queue, EventType.ORDER_VALIDATED)
        if event:
            return self._inventory_lambda.invoke(event)
        return False

    def process_payment(self) -> bool:
        event = self._drain_for_type(self.payment_queue, EventType.INVENTORY_ALLOCATED)
        if event:
            return self._payment_lambda.invoke(event)
        return False

    def process_fulfilment(self) -> bool:
        event = self._drain_for_type(self.fulfilment_queue, EventType.PAYMENT_PROCESSED)
        if event:
            return self._fulfilment_lambda.invoke(event)
        return False

    # ── Lambda Handler Functions ──────────────────────────────────────────────

    def _handle_validation(self, event: SupplyChainEvent) -> bool:
        order = self._orders.get(event.order_id)
        if not order:
            return False
        # Business rule: orders > £50,000 require manual review
        if order.total_value > 50000:
            logger.warning(f"VALIDATION: High-value order {event.order_id} flagged for review")
        validated_event = SupplyChainEvent.create(
            EventType.ORDER_VALIDATED, event.order_id,
            {"validated": True, "total": order.total_value},
            "order-validator",
        )
        order.transition(OrderStatus.VALIDATED, validated_event)
        self._sns_topic.publish(validated_event)
        return True

    def _handle_inventory(self, event: SupplyChainEvent) -> bool:
        order = self._orders.get(event.order_id)
        if not order:
            return False
        allocated_event = SupplyChainEvent.create(
            EventType.INVENTORY_ALLOCATED, event.order_id,
            {"warehouse": "WH-UK-01", "allocated": True},
            "inventory-allocator",
        )
        order.transition(OrderStatus.ALLOCATED, allocated_event)
        self._sns_topic.publish(allocated_event)
        return True

    def _handle_payment(self, event: SupplyChainEvent) -> bool:
        order = self._orders.get(event.order_id)
        if not order:
            return False
        payment_event = SupplyChainEvent.create(
            EventType.PAYMENT_PROCESSED, event.order_id,
            {"payment_ref": f"PAY-{event.order_id[:8]}", "amount": order.total_value},
            "payment-processor",
        )
        order.transition(OrderStatus.ALLOCATED, payment_event)  # stays allocated until dispatch
        self._sns_topic.publish(payment_event)
        return True

    def _handle_fulfilment(self, event: SupplyChainEvent) -> bool:
        order = self._orders.get(event.order_id)
        if not order:
            return False
        dispatch_event = SupplyChainEvent.create(
            EventType.SHIPMENT_DISPATCHED, event.order_id,
            {"carrier": "DHL", "tracking": f"TRK-{event.order_id[:8]}"},
            "fulfilment-dispatcher",
        )
        order.transition(OrderStatus.DISPATCHED, dispatch_event)
        self._sns_topic.publish(dispatch_event)
        return True

    # ── Query ─────────────────────────────────────────────────────────────────

    def get_order(self, order_id: str) -> Optional[Order]:
        return self._orders.get(order_id)

    def get_pipeline_metrics(self) -> dict:
        return {
            "total_orders": len(self._orders),
            "sns_published": self._sns_topic.published_count,
            "validation_processed": self._validation_lambda.invocations,
            "inventory_processed": self._inventory_lambda.invocations,
            "payment_processed": self._payment_lambda.invocations,
            "fulfilment_processed": self._fulfilment_lambda.invocations,
            "validation_failures": self._validation_lambda.failures,
        }

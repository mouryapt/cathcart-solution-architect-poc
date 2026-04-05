"""Tests for event_driven_architecture.py — supply chain event pipeline."""

import pytest
from event_driven_architecture import (
    OrderProcessingPipeline, OrderStatus, EventType,
    SupplyChainEvent, MessageQueue, SNSTopic
)


@pytest.fixture
def pipeline():
    return OrderProcessingPipeline()


@pytest.fixture
def sample_items():
    return [
        {"sku": "SKU-001", "qty": 2, "price": 49.99},
        {"sku": "SKU-002", "qty": 1, "price": 199.00},
    ]


class TestMessageQueue:
    def test_enqueue_and_dequeue(self, pipeline):
        q = MessageQueue("test-queue")
        event = SupplyChainEvent.create(EventType.ORDER_CREATED, "ORD-001", {}, "test")
        q.enqueue(event)
        assert q.depth == 1
        dequeued = q.dequeue()
        assert dequeued.order_id == "ORD-001"
        assert q.depth == 0

    def test_dequeue_empty_returns_none(self):
        q = MessageQueue("empty-queue")
        assert q.dequeue() is None

    def test_processed_count_increments(self):
        q = MessageQueue("count-queue")
        event = SupplyChainEvent.create(EventType.ORDER_CREATED, "ORD-001", {}, "test")
        q.enqueue(event)
        q.dequeue()
        assert q.processed_count == 1


class TestSNSTopic:
    def test_fan_out_delivers_to_all_subscribers(self):
        topic = SNSTopic("test-topic")
        q1, q2, q3 = MessageQueue("q1"), MessageQueue("q2"), MessageQueue("q3")
        for q in [q1, q2, q3]:
            topic.subscribe(q)
        event = SupplyChainEvent.create(EventType.ORDER_CREATED, "ORD-X", {}, "test")
        count = topic.publish(event)
        assert count == 3
        assert q1.depth == 1
        assert q2.depth == 1
        assert q3.depth == 1

    def test_published_count_tracks_messages(self):
        topic = SNSTopic("count-topic")
        q = MessageQueue("q")
        topic.subscribe(q)
        for i in range(5):
            event = SupplyChainEvent.create(EventType.ORDER_CREATED, f"ORD-{i}", {}, "test")
            topic.publish(event)
        assert topic.published_count == 5


class TestOrderSubmission:
    def test_submit_order_creates_order(self, pipeline, sample_items):
        order = pipeline.submit_order("CUST-001", sample_items, "London, UK")
        assert order.order_id.startswith("ORD-")
        assert order.status == OrderStatus.CREATED

    def test_submit_order_calculates_total(self, pipeline, sample_items):
        order = pipeline.submit_order("CUST-001", sample_items, "London, UK")
        expected = 2 * 49.99 + 1 * 199.00
        assert abs(order.total_value - expected) < 0.01

    def test_submit_order_publishes_to_queues(self, pipeline, sample_items):
        pipeline.submit_order("CUST-001", sample_items, "London, UK")
        # All 5 subscriber queues should receive the ORDER_CREATED event
        assert pipeline.validation_queue.depth >= 1
        assert pipeline.inventory_queue.depth >= 1
        assert pipeline.payment_queue.depth >= 1

    def test_submit_order_records_event(self, pipeline, sample_items):
        order = pipeline.submit_order("CUST-001", sample_items, "London, UK")
        assert len(order.events) == 1
        assert order.events[0].event_type == EventType.ORDER_CREATED


class TestOrderProcessingPipeline:
    def test_validation_transitions_to_validated(self, pipeline, sample_items):
        order = pipeline.submit_order("CUST-001", sample_items, "London")
        pipeline.process_validation()
        updated = pipeline.get_order(order.order_id)
        assert updated.status == OrderStatus.VALIDATED

    def test_full_pipeline_happy_path(self, pipeline, sample_items):
        order = pipeline.submit_order("CUST-002", sample_items, "Manchester")

        # Step 1: Validation
        assert pipeline.process_validation()
        assert pipeline.get_order(order.order_id).status == OrderStatus.VALIDATED

        # After validation, validation_queue published ORDER_VALIDATED → fills queues again
        # Step 2: Inventory allocation
        assert pipeline.process_inventory()
        assert pipeline.get_order(order.order_id).status == OrderStatus.ALLOCATED

        # Step 3: Payment processing
        assert pipeline.process_payment()

        # Step 4: Fulfilment
        assert pipeline.process_fulfilment()
        final = pipeline.get_order(order.order_id)
        assert final.status == OrderStatus.DISPATCHED

    def test_pipeline_metrics_track_invocations(self, pipeline, sample_items):
        pipeline.submit_order("CUST-003", sample_items, "Leeds")
        pipeline.process_validation()
        metrics = pipeline.get_pipeline_metrics()
        assert metrics["total_orders"] == 1
        assert metrics["validation_processed"] == 1

    def test_multiple_orders_independent(self, pipeline, sample_items):
        o1 = pipeline.submit_order("CUST-004", sample_items, "Bristol")
        o2 = pipeline.submit_order("CUST-005", [{"sku": "SKU-X", "qty": 1, "price": 10.0}], "London")
        pipeline.process_validation()
        pipeline.process_validation()
        assert pipeline.get_order(o1.order_id).status == OrderStatus.VALIDATED
        assert pipeline.get_order(o2.order_id).status == OrderStatus.VALIDATED

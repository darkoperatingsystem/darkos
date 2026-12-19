"""Unit and integration tests for OpenTelemetry distributed tracing core."""

import asyncio
import pytest

from darkos.telemetry.otel_hooks import (
    extract_frame_metadata,
    extract_task_context,
    inject_frame_metadata,
    instrument_task_env,
    trace_function,
)
from darkos.telemetry.otel_models import (
    Span,
    SpanKind,
    SpanStatus,
    TraceContext,
    sanitize_attributes,
)
from darkos.telemetry.otel_tracer import (
    SpanTracer,
    get_active_span,
    get_tracer,
    reset_tracer,
    set_tracer,
)


def test_traceparent_codec() -> None:
    """Test W3C traceparent formatting and parsing validation."""
    ctx = TraceContext.generate(sampled=True, tracestate="rojo=1")
    header = ctx.to_traceparent()
    assert header.startswith("00-")
    assert len(header) == 55

    parsed = TraceContext.from_traceparent(header, tracestate="rojo=1")
    assert parsed is not None
    assert parsed.trace_id == ctx.trace_id
    assert parsed.span_id == ctx.span_id
    assert parsed.trace_flags == "01"
    assert parsed.tracestate == "rojo=1"

    # Child derivation
    child = ctx.spawn_child()
    assert child.trace_id == ctx.trace_id
    assert child.span_id != ctx.span_id
    assert child.trace_flags == ctx.trace_flags

    # Invalid headers
    assert TraceContext.from_traceparent("") is None
    assert TraceContext.from_traceparent("01-" + "a" * 32 + "-" + "b" * 16 + "-01") is None
    assert TraceContext.from_traceparent("00-" + "0" * 32 + "-" + "b" * 16 + "-01") is None
    assert TraceContext.from_traceparent("00-" + "a" * 32 + "-" + "0" * 16 + "-01") is None
    assert TraceContext.from_traceparent("invalid-traceparent") is None


def test_span_attributes_and_redaction() -> None:
    """Test secret redaction filter on span attributes and events."""
    raw_attrs = {
        "user.id": "operator-42",
        "api_key": "secret-12345",
        "auth_token": "bearer-xyz",
        "nested": {"db_password": "supersecret", "pool_size": 10},
    }
    cleaned = sanitize_attributes(raw_attrs)
    assert cleaned["user.id"] == "operator-42"
    assert cleaned["api_key"] == "[REDACTED]"
    assert cleaned["auth_token"] == "[REDACTED]"
    assert cleaned["nested"]["db_password"] == "[REDACTED]"
    assert cleaned["nested"]["pool_size"] == 10

    ctx = TraceContext.generate()
    span = Span(name="test_span", context=ctx, attributes=raw_attrs)
    assert span.attributes["api_key"] == "[REDACTED]"

    span.set_attribute("master_secret", "forbidden")
    assert span.attributes["master_secret"] == "[REDACTED]"

    span.add_event("checkpoint", {"token": "leak"})
    assert span.events[0].attributes["token"] == "[REDACTED]"

    otlp = span.to_otlp_dict()
    assert otlp["name"] == "test_span"
    assert otlp["traceId"] == ctx.trace_id


def test_span_tracer_lifecycle_and_ring_buffer() -> None:
    """Test tracer context management, nesting, errors, and bounded ring buffer."""
    tracer = SpanTracer(service_name="test_service", max_spans=10)

    # Nesting test
    with tracer.start_span("parent_span") as parent:
        assert get_active_span() is parent
        with tracer.start_span("child_span") as child:
            assert get_active_span() is child
            assert child.context.trace_id == parent.context.trace_id
            assert child.parent_span_id == parent.context.span_id
        assert get_active_span() is parent
    assert get_active_span() is None

    # Error capturing test
    with pytest.raises(ValueError, match="intentional failure"):
        with tracer.start_span("failing_span") as fail_span:
            raise ValueError("intentional failure")

    spans = tracer.get_spans()
    assert len(spans) == 3
    failed_span = spans[-1]
    assert failed_span.status == SpanStatus.ERROR
    assert "intentional failure" in (failed_span.status_message or "")
    assert len(failed_span.events) == 1
    assert failed_span.events[0].name == "exception"

    # Ring buffer capacity eviction
    for i in range(15):
        with tracer.start_span(f"spam_{i}"):
            pass
    assert len(tracer.get_spans()) == 10
    assert tracer.get_spans()[-1].name == "spam_14"


def test_carrier_injection_and_extraction() -> None:
    """Test injection and extraction into dictionary carriers."""
    tracer = SpanTracer()
    with tracer.start_span("dispatch_task") as span:
        carrier: dict[str, str] = {}
        tracer.inject(carrier)
        assert "traceparent" in carrier
        assert carrier["traceparent"] == span.context.to_traceparent()

        extracted = tracer.extract(carrier)
        assert extracted is not None
        assert extracted.trace_id == span.context.trace_id
        assert extracted.span_id == span.context.span_id

        # Case-insensitivity check
        upper_carrier = {"TRACEPARENT": carrier["traceparent"]}
        assert tracer.extract(upper_carrier) is not None


def test_async_coroutine_propagation() -> None:
    """Test async context isolation and trace decorators across coroutines."""
    tracer = SpanTracer(service_name="async_test")
    set_tracer(tracer)

    @trace_function(name="async_worker", tracer=tracer)
    async def worker(worker_id: int) -> int:
        await asyncio.sleep(0.01)
        active = get_active_span()
        assert active is not None
        assert active.name == "async_worker"
        return worker_id * 2

    async def run_scenario() -> None:
        with tracer.start_span("root_batch") as root:
            results = await asyncio.gather(worker(1), worker(2), worker(3))
            assert results == [2, 4, 6]

        recorded = tracer.get_spans()
        assert len(recorded) == 4
        for child in recorded[:3]:
            assert child.context.trace_id == root.context.trace_id
            assert child.parent_span_id == root.context.span_id

    asyncio.run(run_scenario())
    reset_tracer()


def test_task_env_and_frame_metadata_hooks() -> None:
    """Test process environment instrumentation and frame metadata propagation."""
    ctx = TraceContext.generate(tracestate="con=active")
    env = instrument_task_env(env={"PATH": "/bin"}, context=ctx)
    assert env["TRACEPARENT"] == ctx.to_traceparent()
    assert env["TRACESTATE"] == "con=active"

    extracted = extract_task_context(env)
    assert extracted is not None
    assert extracted.trace_id == ctx.trace_id
    assert extracted.tracestate == "con=active"

    # Frame metadata
    frame: dict[str, str] = {}
    inject_frame_metadata(frame, context=ctx)
    assert frame["traceparent"] == ctx.to_traceparent()
    frame_ctx = extract_frame_metadata(frame)
    assert frame_ctx is not None
    assert frame_ctx.trace_id == ctx.trace_id

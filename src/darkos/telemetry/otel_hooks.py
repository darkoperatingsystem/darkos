"""Telemetry hooks, function tracing decorators, and environment propagators."""

from __future__ import annotations

import asyncio
import functools
import os
from typing import Any, Callable, Optional

from .otel_models import SpanKind, TraceContext
from .otel_tracer import SpanTracer, get_active_span, get_tracer


def trace_function(
    name: Optional[str] = None,
    kind: SpanKind = SpanKind.INTERNAL,
    attributes: Optional[dict[str, Any]] = None,
    tracer: Optional[SpanTracer] = None,
) -> Callable:
    """Decorator to trace synchronous or asynchronous function execution."""

    def decorator(fn: Callable) -> Callable:
        span_name = name or fn.__qualname__
        code_attrs = {
            "code.function": fn.__name__,
            "code.filepath": getattr(getattr(fn, "__code__", None), "co_filename", ""),
            "code.lineno": getattr(getattr(fn, "__code__", None), "co_firstlineno", 0),
        }
        base_attrs = {**code_attrs, **(attributes or {})}

        if asyncio.iscoroutinefunction(fn):

            @functools.wraps(fn)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                active_tracer = tracer or get_tracer()
                with active_tracer.start_span(
                    span_name, kind=kind, attributes=base_attrs
                ):
                    return await fn(*args, **kwargs)

            return async_wrapper

        @functools.wraps(fn)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            active_tracer = tracer or get_tracer()
            with active_tracer.start_span(
                span_name, kind=kind, attributes=base_attrs
            ):
                return fn(*args, **kwargs)

        return sync_wrapper

    return decorator


def instrument_task_env(
    env: Optional[dict[str, str]] = None,
    context: Optional[TraceContext] = None,
) -> dict[str, str]:
    """Enrich subprocess environment with W3C TRACEPARENT and TRACESTATE."""
    target_env = dict(os.environ if env is None else env)
    ctx = context
    if ctx is None:
        active = get_active_span()
        if active is not None:
            ctx = active.context
        else:
            ctx = TraceContext.generate()

    target_env["TRACEPARENT"] = ctx.to_traceparent()
    if ctx.tracestate:
        target_env["TRACESTATE"] = ctx.tracestate
    return target_env


def extract_task_context(env: Optional[dict[str, str]] = None) -> Optional[TraceContext]:
    """Extract W3C TraceContext from environment dictionary or os.environ."""
    target_env = os.environ if env is None else env
    tp = None
    ts = ""
    for k, v in target_env.items():
        lk = k.lower()
        if lk == "traceparent":
            tp = str(v)
        elif lk == "tracestate":
            ts = str(v)
    if tp:
        return TraceContext.from_traceparent(tp, tracestate=ts)
    return None


def inject_frame_metadata(
    frame_meta: dict[str, Any], context: Optional[TraceContext] = None
) -> dict[str, Any]:
    """Inject W3C trace context into frame or packet metadata."""
    ctx = context or (get_active_span().context if get_active_span() else None)
    if ctx is not None:
        frame_meta["traceparent"] = ctx.to_traceparent()
        if ctx.tracestate:
            frame_meta["tracestate"] = ctx.tracestate
    return frame_meta


def extract_frame_metadata(frame_meta: dict[str, Any]) -> Optional[TraceContext]:
    """Extract W3C TraceContext from frame or packet metadata."""
    tp = frame_meta.get("traceparent")
    if tp:
        ts = str(frame_meta.get("tracestate", ""))
        return TraceContext.from_traceparent(str(tp), tracestate=ts)
    return None

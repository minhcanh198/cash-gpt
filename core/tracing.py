"""
OpenTelemetry tracing initializer.

Reads OTEL_EXPORTER_OTLP_ENDPOINT from the environment (auto-injected by GreenNode
or set manually in the runtime's env vars).  Tries gRPC first (most cloud-native
collectors use gRPC on port 4317), falls back to HTTP (port 4318).

If the env var is absent, a no-op tracer is used and nothing is exported.
"""

import logging
import os

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource, SERVICE_NAME
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

logger = logging.getLogger(__name__)

_tracer: trace.Tracer | None = None


def init_tracing(service_name: str = "smart-ewallet") -> None:
    global _tracer

    runtime_id = os.environ.get("GREENNODE_RUNTIME_ID", "")
    resource = Resource({
        SERVICE_NAME: service_name,
        "greennode_runtime_id": runtime_id,
    })
    provider = TracerProvider(resource=resource)

    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "").strip()
    logger.warning(
        "tracing: init service=%s runtime_id=%s endpoint=%s",
        service_name, runtime_id or "(not set)", endpoint or "(not set)",
    )
    if endpoint:
        exporter = _make_exporter(endpoint)
        if exporter:
            provider.add_span_processor(BatchSpanProcessor(exporter))
    else:
        logger.warning("tracing: OTEL_EXPORTER_OTLP_ENDPOINT not set — spans not exported")

    trace.set_tracer_provider(provider)
    _tracer = trace.get_tracer("smart-ewallet")


def _make_exporter(endpoint: str):
    # gRPC first — auto-reads OTEL_EXPORTER_OTLP_ENDPOINT from env, no explicit params
    # that might vary across SDK versions (avoids insecure/credentials arg differences)
    try:
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
            OTLPSpanExporter as GrpcExporter,
        )
        exporter = GrpcExporter()
        logger.warning("tracing: OTLP gRPC ready (endpoint=%s)", endpoint)
        return exporter
    except Exception as grpc_err:
        logger.warning("tracing: gRPC exporter failed (%s), trying HTTP", grpc_err)

    # Fall back to HTTP (port 4318)
    try:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
            OTLPSpanExporter as HttpExporter,
        )
        traces_url = endpoint.rstrip("/")
        if not traces_url.endswith("/v1/traces"):
            traces_url += "/v1/traces"
        exporter = HttpExporter(endpoint=traces_url)
        logger.warning("tracing: OTLP HTTP ready → %s", traces_url)
        return exporter
    except Exception as http_err:
        logger.warning("tracing: both exporters failed (%s) — no spans", http_err)
        return None


def get_tracer() -> trace.Tracer:
    global _tracer
    if _tracer is None:
        init_tracing()
    return _tracer

from fastapi import FastAPI


def test_otel_packages_import_and_instrument():
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    from opentelemetry.sdk.trace import TracerProvider

    assert OTLPSpanExporter and HTTPXClientInstrumentor and TracerProvider
    FastAPIInstrumentor.instrument_app(FastAPI())

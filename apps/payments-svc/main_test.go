package main

import (
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func testHandler(cfg config) http.Handler {
	logger := slog.New(slog.NewJSONHandler(io.Discard, nil))
	return newServer(cfg, logger).routes()
}

func post(h http.Handler, body string) *httptest.ResponseRecorder {
	req := httptest.NewRequest(http.MethodPost, "/charge", strings.NewReader(body))
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, req)
	return rec
}

func TestHealth(t *testing.T) {
	h := testHandler(config{})
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/healthz", nil))
	if rec.Code != http.StatusOK {
		t.Fatalf("expected 200, got %d", rec.Code)
	}
}

func TestChargeSuccess(t *testing.T) {
	rec := post(testHandler(config{}), `{"order_id":"o-1","amount":49.9}`)
	if rec.Code != http.StatusOK {
		t.Fatalf("expected 200, got %d", rec.Code)
	}
	if !strings.Contains(rec.Body.String(), "transaction_id") {
		t.Fatalf("missing transaction_id in %s", rec.Body.String())
	}
}

func TestChargeInvalid(t *testing.T) {
	rec := post(testHandler(config{}), `{"order_id":"","amount":-1}`)
	if rec.Code != http.StatusBadRequest {
		t.Fatalf("expected 400, got %d", rec.Code)
	}
}

func TestChargeInjectedFailure(t *testing.T) {
	rec := post(testHandler(config{failureRate: 1.0}), `{"order_id":"o-2","amount":10}`)
	if rec.Code != http.StatusServiceUnavailable {
		t.Fatalf("expected 503, got %d", rec.Code)
	}
}

func TestMetricsExposed(t *testing.T) {
	h := testHandler(config{})
	post(h, `{"order_id":"o-3","amount":5}`)
	rec := httptest.NewRecorder()
	h.ServeHTTP(rec, httptest.NewRequest(http.MethodGet, "/metrics", nil))
	if !strings.Contains(rec.Body.String(), "http_requests_total") {
		t.Fatal("http_requests_total not found in /metrics")
	}
}

"""Offline by default. Optional chat clients are supplied by a trusted caller."""
from collections import Counter
from collections.abc import Mapping
from itertools import islice
import json
from .anomalies import detect

GUIDANCE = {
    "timeout": "Compare response times against the configured timeout.",
    "tls_error": "Check the certificate chain, hostname and expiry.",
    "connection_error": "Check DNS and service reachability from the worker.",
    "server_error": "Review server and upstream logs for 5xx responses.",
    "client_error": "Verify the request path and access policy for 4xx responses.",
    "other": "Review the failed check and its configured expectations.",
}


def category(row):
    error = row.get("error")
    if error in ("timeout", "tls_error", "connection_error"):
        return error
    status = row.get("status_code")
    if type(status) is int:
        if 500 <= status <= 599:
            return "server_error"
        if 400 <= status <= 499:
            return "client_error"
    return "other"


def prioritize(counts, provider, model, client):
    """An authenticated chat-completions client may rank observed signals only."""
    if provider not in ("openai", "deepseek") or not isinstance(model, str) or not model.strip() or client is None:
        return None
    try:
        result = client.chat.completions.create(
            model=model, timeout=5,
            messages=[
                {"role": "system", "content": (
                    "Choose the highest priority diagnostic signal from the observed "
                    "counts. Return only its exact key without explanation.")},
                {"role": "user", "content": json.dumps(dict(counts), sort_keys=True)},
            ],
        )
        # A truncated or refused answer can still start with a valid signal.
        if len(result.choices) != 1:
            return None
        completion = result.choices[0]
        if completion.finish_reason != "stop" or getattr(completion.message, "refusal", None):
            return None
        content = completion.message.content
        if not isinstance(content, str) or len(content) > 128:
            return None
        choice = content.strip()
        return choice if choice in counts else None
    except Exception:
        # Provider exceptions may contain sensitive request information.
        return None


def analyze(rows, *, provider=None, model=None, client=None):
    """Summarize at most 100 newest-first checks without inferring root cause."""
    samples = []
    contiguous = 0
    for index, row in enumerate(islice(rows, 100)):
        if not isinstance(row, Mapping) or type(row.get("healthy")) is not bool:
            continue
        samples.append(row)
        # Historical counts tolerate gaps. Current trends require an unbroken prefix.
        if index == contiguous:
            contiguous += 1
    counts = Counter(category(r) for r in samples if not r["healthy"])
    report = {
        "source": "offline",
        "anomalies": detect(samples[:contiguous]),
        "checks": len(samples),
        "failures": sum(counts.values()),
        "signals": dict(counts),
        "latest": "unknown" if not contiguous else "passed" if samples[0]["healthy"] else "failed",
        "priority": None,
        "next_check": "Collect more samples." if not contiguous else "Continue monitoring.",
    }
    if counts:
        selected = prioritize(counts, provider, model, client)
        if selected:
            report["source"] = provider
        key = selected or counts.most_common(1)[0][0]
        report.update(priority=key, next_check=GUIDANCE[key])
    return report

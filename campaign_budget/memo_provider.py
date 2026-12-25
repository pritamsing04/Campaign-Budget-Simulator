"""Explicit, credential-safe OpenAI Responses adapter for memo claim references."""

import http.client
import json
import os
import ssl
import time

from .source import ValidationError

MAX_ATTEMPTS = 3
TIMEOUT_SECONDS = 15
MAX_RESPONSE_BYTES = 256 * 1024
RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504}
INSTRUCTIONS = """Return only the requested claim references and approved limitation codes.
The application renders the exact numeric fields. Do not add prose or values.
Include every policy contrast once in the direction stored in the packet. For
historical and policy claims include all schema-listed field keys in schema order.
Interpret sparse and unavailable by status. For usable bounds, positive means
lower > 0, negative means upper < 0, spans_zero means lower < 0 < upper,
zero_interval means both equal zero, and touches_zero means just one equals zero.
Recommend any policy only when its usable lower bound versus no send and
each direct alternative is strictly positive, reversing a stored comparison by
negating and swapping interval endpoints where needed. If no policy qualifies,
choose option_random when random has supported positive incrementality,
otherwise option_recency when recency does. If neither qualifies, choose
withhold_rollout. Sparse and unavailable intervals never qualify. Select one or
two distinct limitations from the schema. Use the packet campaign and budget.
"""


def _unique_object(pairs):
    result = {}
    for name, value in pairs:
        if name in result:
            raise ValueError("Duplicate JSON field")
        result[name] = value
    return result


def _read_json(content):
    try:
        return json.loads(content, object_pairs_hook=_unique_object)
    except (ValueError, UnicodeError):
        raise ValidationError("OpenAI returned malformed JSON") from None


def _proposal(response):
    if not isinstance(response, dict) or response.get("status") != "completed":
        raise ValidationError("OpenAI did not complete the memo response")
    output = response.get("output")
    if not isinstance(output, list) or any(not isinstance(item, dict) for item in output):
        raise ValidationError("OpenAI returned an invalid memo response envelope")
    messages = [item for item in output if item.get("type") == "message"]
    if len(messages) != 1 or messages[0].get("role") != "assistant":
        raise ValidationError("OpenAI returned an invalid memo response envelope")
    content = messages[0].get("content")
    if not isinstance(content, list) or len(content) != 1 or not isinstance(content[0], dict):
        raise ValidationError("OpenAI returned an invalid memo response envelope")
    part = content[0]
    if part.get("type") != "output_text" or not isinstance(part.get("text"), str):
        raise ValidationError("OpenAI did not return structured memo text")
    return _read_json(part["text"])


def openai_proposal(packet, schema):
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    model = os.environ.get("CAMPAIGN_BUDGET_OPENAI_MODEL", "").strip()
    if not key or not model:
        raise ValidationError("OpenAI requires OPENAI_API_KEY and CAMPAIGN_BUDGET_OPENAI_MODEL")
    if not key.isascii() or any(ch.isspace() for ch in key):
        raise ValidationError("OPENAI_API_KEY must be a single nonempty token")
    body = json.dumps({
        "model": model,
        "instructions": INSTRUCTIONS,
        "input": json.dumps(packet, ensure_ascii=False, separators=(",", ":")),
        "text": {"format": {"type": "json_schema", "name": "campaign_budget_memo",
                            "strict": True, "schema": schema}},
        "max_output_tokens": 4096,
        "store": False,
    }).encode("utf-8")
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    for attempt in range(MAX_ATTEMPTS):
        connection = http.client.HTTPSConnection("api.openai.com", timeout=TIMEOUT_SECONDS)
        try:
            connection.request("POST", "/v1/responses", body, headers)
            with connection.getresponse() as response:
                if response.status == 200:
                    payload = response.read(MAX_RESPONSE_BYTES + 1)
                    if len(payload) > MAX_RESPONSE_BYTES:
                        raise ValidationError("OpenAI response exceeded the permitted size")
                    return _proposal(_read_json(payload))
                if response.status not in RETRYABLE_STATUS:
                    raise ValidationError(f"OpenAI rejected the request (HTTP {response.status})")
                failure = f"HTTP {response.status}"
        except ssl.SSLCertVerificationError:
            raise ValidationError("OpenAI TLS certificate verification failed") from None
        except (OSError, http.client.HTTPException):
            failure = "network or timeout error"
        finally:
            connection.close()
        if attempt + 1 < MAX_ATTEMPTS:
            time.sleep(2 ** attempt)
    raise ValidationError(f"OpenAI failed after {MAX_ATTEMPTS} attempts ({failure})")

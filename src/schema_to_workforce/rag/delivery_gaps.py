"""Record incomplete model output without filling in model reasoning or retrying."""
from copy import deepcopy

DELIVERY_POLICY = "1022-output-gaps-v1-no-reanswer"
OUTPUT_RULES = """OUTPUT DELIVERY REQUIREMENTS:
Return the requested JSON object and ALL required fields on the first response.
Select actual supplied source IDs and explain scope and necessary references.
Use an explicit null or empty array to report information you cannot establish;
never invent a source, fact or explanation to fill a required field. Explain the
uncertainty when possible. The program records omissions and forwards originals
and incomplete judgments downstream; it does not ask you to redo the answer.
Downstream agents must assess the originals themselves. Missing explanations
are not proof that a passage is irrelevant or that a code is incorrect.
"""


def output_gaps(stage, payload, required=(), errors=(), *, check_scope_explanations=True):
    """Keep exact error messages and field paths; no generated substitute reasons."""
    gaps = []
    if not isinstance(payload, dict):
        gaps.append({"stage": stage, "field": "$", "kind": "invalid_response",
                     "message": "未取得可解析的JSON对象，保留原始回复和已提供原文，不重答。"})
    else:
        for field in required:
            value = payload.get(field)
            if field not in payload or value is None or isinstance(value, str) and not value.strip():
                gaps.append({"stage": stage, "field": field, "kind": "missing_field",
                             "message": "输出遗漏或留空字段：" + field})
        checks = payload.get("scope_checks", [])
        scope_field = "scope_checks"
        if isinstance(payload.get("scope_check"), dict):
            checks = [payload["scope_check"]]
            scope_field = "scope_check"
        for check in checks if check_scope_explanations and isinstance(checks, list) else []:
            if isinstance(check, dict) and not str(check.get("reasoning") or "").strip():
                gaps.append({"stage": stage, "field": scope_field + ".reasoning",
                    "chunk_id": check.get("chunk_id"), "kind": "missing_explanation",
                    "message": "该段原文的适用范围解释未提供。"})
        for request in payload.get("context_requests", []) if isinstance(payload.get("context_requests"), list) else []:
            if isinstance(request, dict) and not str(request.get("reason") or "").strip():
                gaps.append({"stage": stage, "field": "context_requests.reason",
                    "kind": "missing_explanation", "request": deepcopy(request),
                    "message": "补取请求缺少理由，保留目标信息交给下游；程序不编造补取理由。"})
    for error in errors or []:
        message = error.get("message") if isinstance(error, dict) else str(error)
        gaps.append({"stage": stage, "field": "$", "kind": "validation_error",
                     "message": message, "validation_error": deepcopy(error)})
    return gaps

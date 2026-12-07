"""Render a readable view of existing real batch outputs; never assign codes."""
import html
import json
from pathlib import Path
import sys

folder = Path(sys.argv[1]).resolve()
tasks = json.loads((folder / "questions.json").read_text())
manifest = json.loads((folder / "manifest.json").read_text())

def esc(value):
    return html.escape(str(value if value is not None else ""))

def arr(value):
    if isinstance(value, str):
        try: value = json.loads(value)
        except ValueError: return []
    return value if isinstance(value, list) else []

def details(title, body):
    return f"<details><summary>{esc(title)}</summary>{body}</details>"

def pre(value):
    return "<pre>" + esc(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2)) + "</pre>"

items = []
summary = []
integrity = []
for order, task in enumerate(tasks, 1):
    directory = folder / f"{order:02d}_{task['id'].replace('.', '_')}"
    file = directory / "workflow.json"
    if not file.exists(): continue
    output = json.loads(file.read_text())
    stages = output.get("stages", {})
    relevance = stages.get("relevance", {}).get("output", {})
    candidates = relevance.get("best_chunks", [])
    by_id = {c.get("id"): c for c in candidates}
    nodes = {}
    references = {}
    for candidate in candidates:
        meta = candidate.get("metadata", {})
        for n in arr(meta.get("hierarchy")):
            nodes[n["node_id"]] = n.get("heading")
        for n in arr(meta.get("scope_context")):
            nodes[n["node_id"]] = n.get("heading")
            for child in arr(n.get("children")):
                nodes[child["node_id"]] = child.get("heading")
        for r in arr(meta.get("scope_references")):
            references[r["reference_id"]] = r
    def location(cid):
        m = by_id.get(cid, {}).get("metadata", {})
        path = " → ".join(arr(m.get("section_path")))
        return f"PDF页 {m.get('page_num', '?')}–{m.get('page_end', m.get('page_num', '?'))} · {path}"
    def name(cid):
        m = by_id.get(cid, {}).get("metadata", {})
        return m.get("section_title") or nodes.get(cid) or cid
    def scope_view(checks):
        parts = []
        for check in arr(checks):
            cid = check.get("chunk_id")
            refs = []
            for r in arr(check.get("references")):
                known = references.get(r.get("reference_id"), {})
                refs.append(f"<p>{esc(known.get('expression', r.get('reference_id')))} → {esc(nodes.get(r.get('target_node_id'),r.get('target_node_id')))}：{esc(r.get('reasoning'))}</p>")
            parts.append(f"<div class='scope'><b>{esc(name(cid))}</b> · {esc(check.get('status'))}<small>{esc(location(cid))}</small><p>{esc(check.get('reasoning'))}</p>{''.join(refs)}{details('范围依据原文',pre(check.get('basis_quote')))}</div>")
        return "".join(parts)
    code = output.get("assigned_code")
    status = output.get("coding_status", "error")
    proposed = output.get("model_proposed_code")
    displayed = str(code) if code is not None else "待复核"
    supporting = []
    for citation in output.get("citations", []):
        cid = citation.get("chunk_id")
        supporting.append(f"<b>{esc(name(cid))}</b><small>{esc(location(cid))}</small>{pre(citation.get('quote'))}")
    summary.append(f"<tr><td>{order}</td><td><a href='#q{order}'>{esc(task['id'])}</a></td><td>{esc(displayed)}</td><td>{esc(status)}</td><td>{esc('; '.join(str(name(c.get('chunk_id'))) for c in output.get('citations',[])))}</td></tr>")
    blocks = [f"<h2>{order}. {esc(task['id'])} {esc(task['question'])}</h2><p><b>最终编码：{esc(displayed)}</b> · {esc(status)} · 耗时 {esc(output.get('elapsed_seconds'))} 秒</p>",
        f"<p>{esc(output.get('final_answer'))}</p><p>{esc(output.get('code_explanation'))}</p>"]
    if proposed is not None and code is None:
        blocks.append(f"<p class='warning'>模型建议 {esc(proposed)}，但程序核对未通过；最终编码仍为空。</p>")
    blocks += [details("题目原文、解释与编码选项", pre(task)), details("最终引用原文", "".join(supporting) or "<p>没有最终通过核对的引用。</p>")]
    round_blocks = []
    for round_file in sorted(directory.glob("relevance_round_*_output.json")):
        r = json.loads(round_file.read_text())
        source_input = json.loads(round_file.with_name(round_file.name.replace("_output", "_input")).read_text())
        lookup = {c["id"]: c for c in source_input["chunks"]}
        table_rows = []
        for judged in r.get("chunks", []):
            original = lookup.get(judged.get("chunk_id"), {})
            m = original.get("metadata", {})
            table_rows.append(f"<tr><td>{esc(m.get('section_title',judged.get('chunk_id')))}<small>页 {esc(m.get('page_num'))} · {esc(' → '.join(arr(m.get('section_path'))))}</small></td><td>{esc(judged.get('score'))}</td><td>{'保留' if judged.get('retained_for_judges') else '排除'}</td><td>{esc(judged.get('reasoning'))}<p>{esc(judged.get('retention_reason'))}</p>{details('对应原文',pre(original.get('content')))}</td></tr>")
        table = "<table><tr><th>条款和位置</th><th>评分</th><th>筛选</th><th>理由与原文</th></tr>" + "".join(table_rows) + "</table>"
        warnings = pre({"missing_evidence": r.get("missing_evidence"), "validation_errors": r.get("validation_errors"), "scope_requests": r.get("scope_requests")})
        round_blocks.append(details(round_file.stem + f" · {r.get('passed_chunks_count')}/{r.get('total_chunks_count')} 保留", table + warnings))
    blocks.append(details("每轮检索和relevance筛选", pre(relevance.get("retrieval_attempts", [])) + "".join(round_blocks)))
    blocks.append(details("章节引用解析、范围补取与缺失信息", pre(stages.get("resolver", {}).get("output"))))
    judged = stages.get("judges", {})
    judge_blocks = []
    for index, j in enumerate(judged.get("output", []), 1):
        narrative = j.get("reasoning") or j.get("feedback") or j.get("rationale") or j.get("analysis")
        judge_blocks.append(f"<h3>Judge {index} · {esc(j.get('agent',j.get('judge_type')))}</h3><p>模型编码：{esc(j.get('assigned_code')) or '未单独给出'} · 回答：{esc(j.get('answer'))} · 范围核对：{esc(j.get('scope_validation'))}</p><p>{esc(narrative)}</p>{scope_view(j.get('scope_checks'))}{details('judge完整回复',pre(j))}")
    if not judge_blocks: judge_blocks = [f"<p>judge阶段：{esc(judged.get('status'))}。原因：{esc(judged.get('reason'))}</p>"]
    blocks.append(details("三个judge的判断及范围依据", "".join(judge_blocks)))
    result = stages.get("result", {}).get("output", {})
    blocks.append(details("Result原始回复和程序核对", scope_view(result.get("scope_checks")) + pre(result)))
    links = " · ".join(f"<a href='{esc(p.relative_to(folder).as_posix())}'>{esc(p.name)}</a>" for p in sorted(directory.glob("*.json*")))
    blocks.append(f"<p>完整审计文件：{links}</p>")
    items.append(f"<article id='q{order}'>{''.join(blocks)}</article>")
    events = [json.loads(line) for line in (directory / "model_calls.jsonl").read_text().splitlines()]
    starts = {x["call_id"] for x in events if x["event"] == "model_start"}
    ends = {x["call_id"] for x in events if x["event"] in {"model_end", "model_error"}}
    integrity.append({"question_id":task["id"],"model_step_calls":len(starts),"all_step_calls_closed":starts==ends,
        "relevance_rounds":len(round_blocks), "workflow_file":str(file.relative_to(folder)),
        "final_code":code,"status":status})

style = "body{font:15px system-ui;max-width:1200px;margin:30px auto;padding:0 20px;line-height:1.6;color:#17212b}table{width:100%;border-collapse:collapse}td,th{padding:8px;border:1px solid #ccc;text-align:left;vertical-align:top}small{display:block;color:#64717d}article{border-top:2px solid #aaa;margin-top:35px}details{margin:12px 0;border:1px solid #ddd;padding:12px}summary{cursor:pointer;font-weight:600}pre{white-space:pre-wrap;overflow-wrap:anywhere;max-height:550px;overflow:auto;background:#f6f8fa;padding:12px}.scope{padding:10px;border-left:3px solid #278866;margin:12px 0}.warning{background:#fff2d6;padding:10px}a{color:#1761b5}"
intro = "<h1>4.pdf · 15题可读审计</h1><p>按用户顺序，使用真实1013流程和DeepSeek。三个judge使用前端默认提示词。空值是系统待复核，不等于0；此报告只展示实际结果，不人工替换编码。</p><p><a href='manifest.json'>版本和参数</a> · <a href='4.pdf'>原始PDF</a> · <a href='questions.json'>题目原文</a> · <a href='summary.csv'>CSV结果</a> · <a href='audit.html'>完整JSON审计视图</a></p>"
page = f"<!doctype html><html lang='zh'><meta charset='utf-8'><title>4.pdf 15题可读审计</title><style>{style}</style>{intro}<table><tr><th>顺序</th><th>题号</th><th>最终编码</th><th>状态</th><th>最终引用条款</th></tr>{''.join(summary)}</table>{''.join(items)}</html>"
(folder / "audit_readable.html").write_text(page)
(folder / "audit_integrity.json").write_text(json.dumps({"batch_status":manifest["status"],"questions":integrity},ensure_ascii=False,indent=2)+"\n")
print("Rendered", len(items), "question audits; model step traces closed:", all(x["all_step_calls_closed"] for x in integrity))

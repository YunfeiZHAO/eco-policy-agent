"""Read saved cases and compare models with identical evidence; no app changes."""
import concurrent.futures
import hashlib
import json
import threading
import time
from pathlib import Path

from dotenv import load_dotenv
from schema_to_workforce.agents.agents import RelevanceAgent, ChatAgent
from schema_to_workforce.rag.evidence_context import EvidenceContext, validate_evidence_groups

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'diagnostics' / 'qwen_scope_20261014'
OUT.mkdir(parents=True, exist_ok=True)
load_dotenv(ROOT / '.env', override=True)


def save(name, data):
    (OUT / name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n')


def record(version, query_id):
    path = ROOT.parent / version / 'data/databases/663720a6/query_history.json'
    return next(r for r in json.loads(path.read_text()) if r['query_id'] == query_id)


deepseek = record('1013 version', '3435d988c056')
qwen = record('1014', '1cd5ccadc644')
qwen_prior = record('1014', 'fac2a4aa1b83')
save('saved_cases.json', {'deepseek': deepseek, 'qwen': qwen, 'qwen_prior': qwen_prior})
chunks = deepseek['workflow_output']['stages']['relevance']['output']['best_chunks']
question = 'Does the agreement include provisions that reconcile e-commerce/digital trade with intellectual property (IP)?'
explanation = qwen['workflow_output']['decompose']['explanation']
save('controlled_input.json', {'question': question, 'explanation': explanation,
    'chunks': chunks, 'individual_judgments': [],
    'note': 'Same complete question and 23 source candidates for all three calls. One evidence-set call per condition; not a full RAG run or a general model benchmark.'})

# Replay the previously issued Chapter 8 request using the existing resolver.
prior = qwen_prior['workflow_output']['stages']['relevance']['output']
requests = prior['retrieval_attempts'][0]['scope_requests']
context = EvidenceContext()
retrieved = context.retrieve_scope(prior['best_chunks'], requests)
save('scope_request_replay.json', {'requests': requests, 'returned': retrieved,
                                 'resolver_report': context.report()})

# Capture the exact public prompts given to the SDK, without credentials.
local = threading.local()
original_step = ChatAgent.step


def audited_step(agent, prompt, *args, **kwargs):
    label = getattr(local, 'label', 'unlabelled')
    save(label + '_prompt.json', {'system': agent.system_message.content,
                               'user': prompt})
    return original_step(agent, prompt, *args, **kwargs)


ChatAgent.step = audited_step


def run(label, key, thinking=False):
    local.label = label
    started = time.monotonic()
    result = {'model': key, 'thinking_enabled': thinking, 'temperature': 0,
              'max_tokens': 16384, 'live_call': True}
    try:
        evaluator = RelevanceAgent(key)
        model = evaluator.model
        model.model_config_dict['temperature'] = 0
        model.model_config_dict['max_tokens'] = 16384
        model._client.max_retries = 0
        model._client.timeout = 120
        if thinking:
            model.model_config_dict['extra_body'] = {'enable_thinking': True}
            model.model_config_dict['stream'] = True
        result['request_config'] = model.model_config_dict
        output = evaluator._evaluate_bundle(question, explanation, chunks, [])
        accepted, errors = validate_evidence_groups(output, chunks)
        result.update({'output': output, 'accepted_groups': accepted,
                       'validation_errors': errors, 'accepted': bool(accepted)})
    except Exception as exc:
        result.update({'error_type': type(exc).__name__,
                       'http_status': getattr(exc, 'status_code', None)})
    result['seconds'] = round(time.monotonic() - started, 2)
    save(label + '.json', result)
    brief = {k: result.get(k) for k in ('model', 'thinking_enabled', 'seconds', 'accepted', 'validation_errors', 'error_type', 'http_status')}
    print(json.dumps({'condition': label, **brief}, ensure_ascii=False), flush=True)
    return result


with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
    cases = [('deepseek_same_evidence', 'deepseek-chat', False),
             ('qwen_non_thinking_same_evidence', 'qwen3.6-27b', False),
             ('qwen_thinking_same_evidence', 'qwen3.6-27b', True)]
    futures = {pool.submit(run, *case): case[0] for case in cases}
    results = {futures[f]: f.result() for f in concurrent.futures.as_completed(futures)}

prompt_hashes = {label: hashlib.sha256((OUT / (label + '_prompt.json')).read_bytes()).hexdigest()
                 for label in results if (OUT / (label + '_prompt.json')).exists()}
save('controlled_summary.json', {'conditions': results, 'prompt_hashes': prompt_hashes,
    'identical_public_prompts': len(set(prompt_hashes.values())) == 1,
    'production_code_modified': False,
    'limitation': 'One evidence-set call per condition; stochastic outputs and different provider defaults remain. This does not measure general model quality.'})

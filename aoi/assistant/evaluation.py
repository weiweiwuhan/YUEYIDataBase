"""Retrieval-only diagnostics; never invokes an LLM or stores chat history."""
import math


def top_k(value):
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 8:
        raise ValueError('top_k须为1至8的整数')
    return value


def source_key(source):
    return (str(source.get('source_type', '')), str(source.get('source_id', '')))


def validate_cases(cases):
    if not isinstance(cases, list) or not 1 <= len(cases) <= 50:
        raise ValueError('评测集须包含1至50个问题')
    result = []
    for case in cases:
        if not isinstance(case, dict):
            raise ValueError('评测问题须为对象')
        question = case.get('question')
        expected = case.get('expected_sources')
        if not isinstance(question, str) or not question.strip() or len(question) > 4000:
            raise ValueError('每个问题须为1至4000个字符')
        if not isinstance(expected, list) or not 1 <= len(expected) <= 10:
            raise ValueError('每个问题须提供1至10个预期来源')
        keys = set()
        for source in expected:
            if not isinstance(source, dict):
                raise ValueError('预期来源须包含source_type和source_id')
            kind, sid = source.get('source_type'), source.get('source_id')
            if not isinstance(kind, str) or not kind.strip() or len(kind) > 100:
                raise ValueError('来源类型格式不正确')
            if isinstance(sid, bool) or not isinstance(sid, (str, int)) or not str(sid).strip() or len(str(sid)) > 200:
                raise ValueError('来源编号格式不正确')
            key = (kind, str(sid))
            if key in keys:
                raise ValueError('同一问题的预期来源不能重复')
            keys.add(key)
        result.append((question.strip(), keys))
    return result


def evaluate(retrieve, cases, k, available):
    """Macro Recall@K, HitRate@K and MRR@K, evaluated against source identities."""
    cases = validate_cases(cases)
    k = top_k(k)
    rows = []
    for question, expected in cases:
        sources = retrieve(question, top_k=k)
        found = [source_key(source) for source in sources]
        hits = expected.intersection(found)
        first_rank = next((rank for rank, key in enumerate(found, 1) if key in expected), None)
        rows.append({'question': question, 'expected_sources': [{'source_type': t, 'source_id': i} for t, i in sorted(expected)],
                     'retrieved_sources': [{'source_type': t, 'source_id': i} for t, i in found],
                     'missing_expected_sources': [{'source_type': t, 'source_id': i} for t, i in sorted(expected - available)],
                     'hit': bool(hits), 'recall': len(hits) / len(expected),
                     'reciprocal_rank': 1 / first_rank if first_rank else 0, 'first_relevant_rank': first_rank})
    count = len(rows)
    return {'top_k': k, 'case_count': count, 'hit_rate_at_k': sum(r['hit'] for r in rows) / count,
            'recall_at_k': math.fsum(r['recall'] for r in rows) / count,
            'mrr_at_k': math.fsum(r['reciprocal_rank'] for r in rows) / count,
            'unavailable_expected_count': sum(len(r['missing_expected_sources']) for r in rows), 'cases': rows,
            'generation_used': False, 'scope': '只评估基础BM25来源召回；实际问答另应用对象与条件过滤。不代表生成答案正确率或视觉模型精度，缺失标签仍计入分母。'}

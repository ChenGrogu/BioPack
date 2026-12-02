"""Independent readiness stages; no stage inherits another stage's success."""

def readiness(classification=None, sources=None, state=None):
    classification, sources, state = classification or {}, sources or {}, state or {}
    caps = classification.get('capabilities', [])
    resolved = [s for s in sources.get('sources', []) if s.get('kind') == 'repository' and s.get('status') == 'resolved']
    evidence = state.get('native_environments', [])
    rows = []
    for cap in caps:
        run = state.get('capabilities', {}).get(cap['capability_id'], {})
        artifacts = run.get('artifacts', {})
        attempts = run.get('attempts', [])
        rows.append({'capability_id': cap['capability_id'], 'name': cap.get('name', cap['capability_id']),
            'entrypoint': cap.get('entrypoint'), 'interface_id': cap.get('contract_id'),
            'interface': cap.get('status', 'not_run'),
            'environment': 'passed' if any(e.get('status') == 'passed' and set(cap.get('source_ids', [])) <= set(e.get('source_ids', [])) for e in evidence) else 'not_run',
            'analysis': run.get('status', 'not_run') if attempts or run.get('reused_bundle') else 'not_run',
            'fidelity': run.get('fidelity', 'not_run'),
            'assets': [{'name': a.get('name', a.get('id', 'asset')), 'status': 'not_verified'} for a in cap.get('required_assets', [])],
            'reason': cap.get('rationale', ''),
            'can_prepare_environment': bool(resolved) and cap.get('status') != 'out_of_scope',
            'next_action': 'prepare_environment' if cap.get('status') in ('needs_contract_extension', 'missing_assets', 'unsupported_task') and resolved else 'inspect_evidence'})
    return {'version': '1.0.0', 'source': 'passed' if resolved else 'not_run',
            'capabilities': rows, 'native_environments': evidence,
            'policy': 'Environment construction, assets, standard-interface matching, analysis and fidelity are independent. Missing model weights may block prediction without blocking installation or training.'}

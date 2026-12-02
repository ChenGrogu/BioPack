"""Read notebook source cells as evidence. Never execute or deserialize outputs."""
import json
from pathlib import Path
from biopack.common import BioPackError, require, sha256


def notebook_evidence(path, relative, max_chars=45000):
    path = Path(path)
    try:
        book = json.loads(path.read_text(encoding='utf-8-sig'))
    except (ValueError, UnicodeError) as exc:
        raise BioPackError('E_NOTEBOOK', f'Invalid notebook JSON: {relative}') from exc
    require(isinstance(book, dict) and book.get('nbformat') == 4
            and isinstance(book.get('cells'), list), 'E_NOTEBOOK',
            f'Expected notebook v4 cells: {relative}')
    cells = []
    for number, cell in enumerate(book['cells'], 1):
        require(isinstance(cell, dict), 'E_NOTEBOOK', f'Invalid cell {number}: {relative}')
        if cell.get('cell_type') not in ('markdown', 'code', 'raw'):
            continue
        source = cell.get('source', '')
        if isinstance(source, list):
            require(all(isinstance(line, str) for line in source), 'E_NOTEBOOK', 'Invalid cell source')
            source = ''.join(source)
        require(isinstance(source, str), 'E_NOTEBOOK', 'Invalid cell source')
        if source.strip():
            cells.append((number, cell['cell_type'], source))
    # Balanced cell allocation prevents a long opening cell hiding the actual usage.
    evidence = []
    remaining = max_chars
    digest = sha256(path)
    for i, (number, kind, source) in enumerate(cells):
        limit = remaining // (len(cells) - i)
        excerpt = source[:limit]
        remaining -= len(excerpt)
        if excerpt:
            evidence.append({'file': relative, 'cell': number, 'cell_type': kind,
                             'line_start': 1, 'text': excerpt, 'sha256': digest,
                             'truncated': len(excerpt) < len(source),
                             'evidence_kind': 'notebook_source_cell',
                             'outputs_omitted': True, 'execution': 'not_run'})
    return evidence

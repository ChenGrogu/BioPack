"""Checked, project-owned PDF extraction for planning (never scientific execution)."""
import importlib.metadata
import uuid
from pathlib import Path
from biopack.common import BioPackError, read_json, require, sha256, write_json


def extract(path, expected_sha256, cache):
    path, cache = Path(path), Path(cache)
    require(path.is_file(), 'E_INPUT', 'Uploaded PDF is no longer available')
    require(sha256(path) == expected_sha256, 'E_CHECKSUM', 'Uploaded PDF changed; import it as a new material version')
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise BioPackError('E_PDF_DEPENDENCY', 'Install BioPack with the agent extra to read PDFs') from exc
    parser = 'pypdf-' + importlib.metadata.version('pypdf')
    # Keep paths usable under Windows' legacy 260-character paths. Full identity
    # is checked inside the receipt, including when a shortened key collides.
    target = cache / (expected_sha256[:24] + '-' + parser + '-v1.json')
    if target.is_file():
        saved = read_json(target)
        if saved.get('source_sha256') == expected_sha256 and saved.get('parser') == parser:
            return saved
    try:
        reader = PdfReader(path)
        require(not reader.is_encrypted or reader.decrypt(''), 'E_PDF_ENCRYPTED', 'PDF requires a password; import an unlocked copy')
        pages = [{'page': i + 1, 'text': page.extract_text() or ''} for i, page in enumerate(reader.pages)]
    except BioPackError:
        raise
    except Exception as exc:
        raise BioPackError('E_PDF_PARSE', 'Cannot read PDF text: ' + str(exc)) from exc
    result = {'source_sha256': expected_sha256, 'parser': parser, 'pages': pages,
              'status': 'text_extracted' if any(p['text'].strip() for p in pages) else 'needs_ocr'}
    cache.mkdir(parents=True, exist_ok=True)
    temporary = cache / (uuid.uuid4().hex[:16] + '.tmp')
    write_json(temporary, result)
    temporary.replace(target)
    return result


def upload_path(store, upload):
    root = (store.root / 'uploads').resolve()
    path = (root / upload['id'] / upload['name']).resolve()
    require(path.is_relative_to(root), 'E_PATH', 'PDF path is outside the upload store')
    require(path.is_file() and sha256(path) == upload['sha256'], 'E_CHECKSUM', 'Uploaded PDF is missing or has changed')
    return path

"""Read dependency declarations as data. Never execute setup.py or R code."""
import configparser
import re
import tomllib
from pathlib import PurePosixPath


def declarations(filename, text):
    name = PurePosixPath(filename.replace('\\', '/')).name.casefold()
    result = []
    try:
        if name == 'pyproject.toml':
            data = tomllib.loads(text).get('project', {})
            result = [{'ecosystem': 'python', 'requirement': x, 'scope': 'runtime'} for x in data.get('dependencies', [])]
            if data.get('requires-python'): result.append({'ecosystem': 'python', 'requirement': data['requires-python'], 'scope': 'interpreter'})
            for group, values in data.get('optional-dependencies', {}).items():
                result += [{'ecosystem': 'python', 'requirement': x, 'scope': 'optional:' + group} for x in values]
        elif re.fullmatch(r'requirements(?:[-_.][a-z0-9_-]+)?\.txt', name):
            result = [{'ecosystem': 'python', 'requirement': line.strip(), 'scope': 'declared_file'}
                      for line in text.splitlines() if line.strip() and not line.lstrip().startswith(('#', '-'))]
        elif name == 'description':
            fields = {}; field = None
            for line in text.splitlines():
                if line[:1].isspace() and field: fields[field] += ' ' + line.strip()
                elif ':' in line:
                    field, value = line.split(':', 1); fields[field] = value.strip()
            for key in ['Depends', 'Imports', 'LinkingTo', 'Suggests']:
                result += [{'ecosystem': 'R', 'requirement': x.strip(), 'scope': key} for x in fields.get(key, '').split(',') if x.strip()]
        elif name == 'setup.cfg':
            cfg = configparser.ConfigParser(interpolation=None); cfg.read_string(text)
            result = [{'ecosystem': 'python', 'requirement': x.strip(), 'scope': 'runtime'}
                      for x in cfg.get('options', 'install_requires', fallback='').splitlines() if x.strip()]
    except (ValueError, TypeError, configparser.Error):
        # Truncated source spans cannot establish a whole manifest.
        return []
    return [x for x in result if isinstance(x['requirement'], str) and len(x['requirement']) <= 2000]

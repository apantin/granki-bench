#!/usr/bin/env python3
"""Проверка перед коммитом: в открытый репозиторий не уходит лишнее.

- файлы только в разрешённых папках;
- файлы данных — только в anchors/, в results/ — только результаты bench;
- в добавленном тексте нет локальных путей и адресов почты;
- файлы не больше 5 МБ;
- наборы эталонов сходятся со своими манифестами;
- замороженные промпты не изменены.

Включить: git config core.hooksPath .githooks
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

ALLOWED_DIRS = {'bench', 'protocols', 'anchors', 'results', 'scripts', 'tests', 'docs', 'rules', 'norms', '.githooks'}
ALLOWED_FILES = {'README.md', 'LICENSE', 'NOTICE.md', '.gitignore', 'pyproject.toml'}
MAX_BYTES = 5 * 1024 * 1024
# Файлы данных — только в наборах эталонов (anchors/), где их сверяет манифест.
DATA_EXT = {'.csv', '.tsv', '.jsonl', '.txt', '.parquet', '.xlsx', '.xls', '.xml', '.html', '.epub', '.fb2',
            '.pdf', '.docx', '.doc', '.rtf', '.zip', '.gz', '.xz', '.bz2', '.tar', '.7z'}
# Profile.aspx?uid= — старый веб-маршрут, не домашняя папка macOS.
# Исключение только для этого точного маршрута; обычные /Users/... не ослаблены.
PRIVATE = re.compile(r'/home/[a-z]|/Users/(?!Profile\.aspx\?uid=)[A-Za-z]|[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.(?:com|ru|me|org|net)\b')


def staged() -> list[str]:
    out = subprocess.run(['git', '-C', str(ROOT), 'diff', '--cached', '--name-only', '--diff-filter=ACMR'],
                         capture_output=True, text=True, check=True).stdout
    return [line for line in out.splitlines() if line]


def staged_blob(path: str) -> bytes:
    return subprocess.run(['git', '-C', str(ROOT), 'show', f':{path}'], capture_output=True, check=True).stdout


def is_result(path: str, data: bytes) -> bool:
    if not path.endswith('.json'):
        return False
    try:
        return json.loads(data).get('kind') in {'pairwise', 'absolute'}
    except (ValueError, AttributeError):
        return False


def norm_problems(path: str, data: bytes) -> list[str]:
    """Норма содержит рецепт и агрегаты, без отдельных текстов и деления."""
    import csv
    import io
    name = Path(path).name
    fields = {
        'domains.csv': ['domain', 'subgenre', 'url_pattern', 'path_prefix', 'author_rule', 'snapshots'],
        'groups.csv': ['domain', 'snapshot', 'subgenre', 'documents', 'sha256'],
    }
    if len(Path(path).parts) != 3 or name not in {*fields, 'recipe.md', 'config.json'}:
        return ['недопустимый файл нормы']
    if name in fields:
        reader = csv.DictReader(io.StringIO(data.decode('utf-8')))
        if reader.fieldnames != fields[name]:
            return ['неверные колонки нормы']
        for row in reader:
            if not re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,}', row.get('domain', '')):
                return ['домен должен быть общим именем площадки без URL и автора']
            if name=='domains.csv':
                if row.get('author_rule')!='metadata-or-host':
                    return ['неизвестное общее правило авторства']
                if any(row['domain'].endswith('.'+p) for p in ('livejournal.com','blogspot.com','liveinternet.ru','diary.ru','teletype.in')):
                    return ['нельзя публиковать домен отдельного автора платформы']
                if re.search(r'/@\w+',row['url_pattern']):
                    return ['шаблон не должен содержать имя автора']
            if name == 'groups.csv':
                if not row['documents'].isdigit() or not re.fullmatch('[0-9a-f]{64}', row['sha256']):
                    return ['неверный агрегат нормы']
    if name == 'config.json':
        try:
            config = json.loads(data)
        except ValueError:
            return ['неверный JSON конфигурации']
        allowed = {'version', 'seed', 'snapshots', 'target', 'min_words', 'max_words', 'min_cyrillic',
                   'domain_cap', 'author_cap', 'dedup_threshold', 'clean_version', 'max_records',
                   'index_method', 'candidate_limit', 'candidate_limits', 'index_blocks', 'paused_domains', 'max_blocks', 'subgenres', 'dependencies', 'provenance_policy', 'language_policy', 'completeness_policy', 'publication_policy', 'primary_text_policy', 'residual_role_policy', 'author_role_policy'}
        if not isinstance(config, dict) or set(config) - allowed:
            return ['недопустимые поля конфигурации нормы']
        if 'provenance_policy' in config and config['provenance_policy'] not in {'rsdn-primary-header-v1','rsdn-primary-header-profile-v2','rsdn-primary-header-profile-translation-v3','primary-header-rsdn-habr-v4','primary-source-rsdn-habr-v5','primary-source-rsdn-habr-kontur-v6','primary-source-rsdn-habr-kontur-liveinternet-v7','primary-source-series-v8','primary-source-livejournal-v9'}:
            return ['неизвестная политика происхождения нормы']
        if 'language_policy' in config:
            if (config['language_policy']!='py3langid-0.4.0-russian-v1' or
                    not isinstance(config.get('dependencies'),dict) or config['dependencies'].get('py3langid')!='0.4.0'):
                return ['неизвестная языковая политика или незакреплённый классификатор']
        if 'completeness_policy' in config:
            if config['completeness_policy']!='explicit-source-cut-v1' or config.get('clean_version') not in ('clean-v20-technical-markup-candidate','clean-v21-editorial-roles-candidate','clean-v22-keyboard-chords-candidate','clean-v23-blogspot-uniform-candidate','clean-v24-code-boundaries-candidate','clean-v25-formatted-code-candidate','clean-v26-command-reference-candidate','clean-v27-publisher-roles-candidate','clean-v28-author-credits-candidate','clean-v29-contextual-blocks-candidate','clean-v30-navigation-candidate','clean-v31-text-tables-candidate','clean-v32-signed-inserts-candidate','clean-v33-body-tails-candidate','clean-v34-service-residue-candidate','clean-v35-console-results-candidate','clean-v36-informative-blocks-candidate','clean-v37-mixed-blocks-candidate','clean-v38-rendered-data-candidate','clean-v39-comment-results-candidate','clean-v40-terminal-navigation-candidate','clean-v43-blog-residue-candidate','clean-v44-bound-introductions-candidate','clean-v45-bound-struck-text-candidate','clean-v46-article-quotations-candidate','clean-v47-quoted-captions-candidate','clean-v48-article-captions-candidate','clean-v49-caption-credits-candidate','clean-v57-caption-tables-candidate','clean-v58-norm-extraction-candidate','clean-v59-native-body-repairs-candidate','clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'):
                return ['неизвестная политика полноты или несовместимая очистка']
        if 'publication_policy' in config and config['publication_policy']!='primary-advertorial-v1':
            return ['неизвестная политика роли публикации']
        if 'primary_text_policy' in config and config['primary_text_policy'] not in ('explicit-primary-text-v1','explicit-primary-text-v2','explicit-primary-text-v3','explicit-primary-text-v4','explicit-primary-text-v5','explicit-primary-text-v6'):
            return ['неизвестная политика типа первичного текста']
        if 'author_role_policy' in config and config['author_role_policy'] not in {'explicit-author-roles-v1','explicit-author-roles-v2'}:
            return ['неизвестная политика авторских ролей']
        if 'residual_role_policy' in config and config['residual_role_policy'] not in ('explicit-residual-roles-v1','explicit-residual-roles-v2','explicit-residual-roles-v3','article-residual-roles-v4','article-residual-roles-v5','article-residual-roles-v6','article-residual-roles-v8','article-residual-roles-v9','article-residual-roles-v10','article-residual-roles-v11'):
            return ['неизвестная политика оставшихся служебных/цитатных ролей']
        paused=config.get('paused_domains',[])
        if not isinstance(paused,list) or any(not isinstance(k,str) or
                not re.fullmatch(r'[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}',k) or
                any(k.endswith('.'+p) for p in ('livejournal.com','blogspot.com','liveinternet.ru','diary.ru','teletype.in'))
                for k in paused) or len(set(paused))!=len(paused):
            return ['пауза источников должна содержать разные общие домены без профилей']
        for field in ('candidate_limits','index_blocks'):
            limits=config.get(field,{})
            if not isinstance(limits,dict) or any(not re.fullmatch(r'[a-z0-9.-]+\.[a-z]{2,}',k) or
                    any(k.endswith('.'+p) for p in ('livejournal.com','blogspot.com','liveinternet.ru','diary.ru','teletype.in','wordpress.com')) or
                    type(v) is not int or v<1 for k,v in limits.items()):
                return ['доменные пределы должны содержать только общие домены и положительные целые числа']
    if re.search(r'"(?:salt|split|split_key|author_id|source_url|validation_exclusion)"\s*:', data.decode()):
        return ['приватное поле в норме']
    return []


def main() -> int:
    problems = []
    for path in staged():
        top = path.split('/', 1)[0]
        if '/' in path and top not in ALLOWED_DIRS or '/' not in path and path not in ALLOWED_FILES:
            problems.append(f'{path}: вне разрешённых путей')
            continue
        data = staged_blob(path)
        suffix = Path(path).suffix.lower()
        if top == 'norms':
            problems += [f'{path}: {p}' for p in norm_problems(path, data)]
        if suffix in DATA_EXT and top not in {'anchors', 'norms'} and not (top == 'protocols' and suffix == '.txt'):  # промпты — .txt
            problems.append(f'{path}: файл данных вне anchors/ — данные только в наборах эталонов с манифестом')
        if top == 'results' and Path(path).name != 'README.md' and not is_result(path, data):
            problems.append(f'{path}: в results/ — только JSON результатов bench (поле kind: pairwise или absolute)')
        if len(data) > MAX_BYTES:
            problems.append(f'{path}: больше 5 МБ')
        if path != 'scripts/check_commit.py':
            found = PRIVATE.search(data.decode('utf-8', 'ignore'))
            if found:
                problems.append(f'{path}: похоже на локальный путь или почту: {found.group(0)}')

    from bench.anchors import AnchorSet
    from bench.protocol import PROTOCOLS, Protocol
    for manifest in sorted((ROOT / 'anchors').glob('*/manifest.csv')):
        problems += [f'anchors/{manifest.parent.name}: {p}' for p in AnchorSet(manifest.parent).verify()]
    for spec in sorted(PROTOCOLS.glob('*/protocol.json')):
        p = Protocol(spec.parent.name)
        for kind in ('pairwise', 'absolute'):
            if kind in p.spec:
                p.prompt(kind)  # падает, если замороженный промпт изменён

    for p in problems:
        print(f'check_commit: {p}', file=sys.stderr)
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())

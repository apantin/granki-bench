#!/usr/bin/env python3
"""Пересборка нормы только по открытому рецепту и Common Crawl.

Рабочие тексты сохраняются вне репозитория по обязательному --work-dir.
Наружу экспортируются только групповые числа и хеши. Приватное деление не читается.
"""
from __future__ import annotations
import argparse
import csv
import hashlib
import json
import re
import sys
import time
import subprocess
from datetime import datetime,timezone
from importlib.metadata import version as package_version
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from bench.cleaning import VERSION,html_article,text_features
from bench.corpus_selection import deduplicate,quota,group_hashes
from index import BASE,HTTP,candidates
from extraction import author_identity,metadata_exclusion,response_body
from bench.provenance import rsdn_primary_header,rsdn_profile_constraints,rsdn_translation_marker,habr_translation_marker
from bench.habr_provenance import habr_source_marker
from bench.kontur_author_origin import kontur_author_origin,kontur_coauthors
from bench.liveinternet_provenance import liveinternet_source_marker
from bench.liveinternet_series_provenance import liveinternet_series_source_marker
from bench.livejournal_provenance import livejournal_source_marker,POLICY as LIVEJOURNAL_POLICY


def canonical(url):
    parsed=urlsplit(url)
    return urlunsplit(('https',(parsed.hostname or '').removeprefix('www.'),parsed.path,'',''))


def build(config:dict,domains:list[dict],work:Path,*,max_seconds:int=14400,max_bytes:int=2*1024**3):
    work=work.resolve()
    if work.resolve().is_relative_to(Path(__file__).resolve().parents[2]):
        raise ValueError('Рабочие тексты должны находиться за пределами открытого репозитория')
    if config['clean_version']==VERSION:
        extractor=html_article
    else:
        from bench.candidates import technical_markup,editorial_roles,keyboard_chords,blogspot_uniform,code_boundaries,formatted_code,command_reference,publisher_roles,author_credits,contextual_blocks,navigation,text_tables,signed_inserts,body_tails,service_residue,console_results,informative_blocks,mixed_blocks,rendered_data,comment_results,terminal_navigation,struck_text,diagnostic_outputs,blog_residue,bound_introductions,bound_struck_text,article_quotations,quoted_captions,article_captions,caption_credits,aside_citations,document_references,publisher_promotions,linked_caption_credits,caption_layouts,legacy_snob_captions,figure_caption_normalization,caption_tables,norm_extraction,native_body_repairs,reviewed_body_repairs,body_completion,fotorama_captions,caption_entities,terminal_feedback,separate_native_captions,caption_presence
        if config['clean_version']==technical_markup.VERSION:
            extractor=technical_markup.extract
        elif config['clean_version']==editorial_roles.VERSION:
            extractor=editorial_roles.extract
        elif config['clean_version']==keyboard_chords.VERSION:
            extractor=keyboard_chords.extract
        elif config['clean_version']==blogspot_uniform.VERSION:
            extractor=blogspot_uniform.extract
        elif config['clean_version']==code_boundaries.VERSION:
            extractor=code_boundaries.extract
        elif config['clean_version']==formatted_code.VERSION:
            extractor=formatted_code.extract
        elif config['clean_version']==command_reference.VERSION:
            extractor=command_reference.extract
        elif config['clean_version']==publisher_roles.VERSION:
            extractor=publisher_roles.extract
        elif config['clean_version']==author_credits.VERSION:
            extractor=author_credits.extract
        elif config['clean_version']==contextual_blocks.VERSION:
            extractor=contextual_blocks.extract
        elif config['clean_version']==navigation.VERSION:
            extractor=navigation.extract
        elif config['clean_version']==text_tables.VERSION:
            extractor=text_tables.extract
        elif config['clean_version']==signed_inserts.VERSION:
            extractor=signed_inserts.extract
        elif config['clean_version']==body_tails.VERSION:
            extractor=body_tails.extract
        elif config['clean_version']==service_residue.VERSION:
            extractor=service_residue.extract
        elif config['clean_version']==console_results.VERSION:
            extractor=console_results.extract
        elif config['clean_version']==informative_blocks.VERSION:
            extractor=informative_blocks.extract
        elif config['clean_version']==mixed_blocks.VERSION:
            extractor=mixed_blocks.extract
        elif config['clean_version']==rendered_data.VERSION:
            extractor=rendered_data.extract
        elif config['clean_version']==comment_results.VERSION:
            extractor=comment_results.extract
        elif config['clean_version']==terminal_navigation.VERSION:
            extractor=terminal_navigation.extract
        elif config['clean_version']==struck_text.VERSION:
            extractor=struck_text.extract
        elif config['clean_version']==diagnostic_outputs.VERSION:
            extractor=diagnostic_outputs.extract
        elif config['clean_version']==blog_residue.VERSION:
            extractor=blog_residue.extract
        elif config['clean_version']==bound_introductions.VERSION:
            extractor=bound_introductions.extract
        elif config['clean_version']==bound_struck_text.VERSION:
            extractor=bound_struck_text.extract
        elif config['clean_version']==article_quotations.VERSION:
            extractor=article_quotations.extract
        elif config['clean_version']==quoted_captions.VERSION:
            extractor=quoted_captions.extract
        elif config['clean_version']==article_captions.VERSION:
            extractor=article_captions.extract
        elif config['clean_version']==caption_credits.VERSION:
            extractor=caption_credits.extract
        elif config['clean_version']==aside_citations.VERSION:
            extractor=aside_citations.extract
        elif config['clean_version']==document_references.VERSION:
            extractor=document_references.extract
        elif config['clean_version']==publisher_promotions.VERSION:
            extractor=publisher_promotions.extract
        elif config['clean_version']==linked_caption_credits.VERSION:
            extractor=linked_caption_credits.extract
        elif config['clean_version']==caption_layouts.VERSION:
            extractor=caption_layouts.extract
        elif config['clean_version']==legacy_snob_captions.VERSION:
            extractor=legacy_snob_captions.extract
        elif config['clean_version']==figure_caption_normalization.VERSION:
            extractor=figure_caption_normalization.extract
        elif config['clean_version']==caption_tables.VERSION:
            extractor=caption_tables.extract
        elif config['clean_version']==norm_extraction.VERSION:
            extractor=norm_extraction.extract
        elif config['clean_version']==native_body_repairs.VERSION:
            extractor=native_body_repairs.extract
        elif config['clean_version']==reviewed_body_repairs.VERSION:
            extractor=reviewed_body_repairs.extract
        elif config['clean_version']==body_completion.VERSION:
            extractor=body_completion.extract
        elif config['clean_version']==fotorama_captions.VERSION:
            extractor=fotorama_captions.extract
        elif config['clean_version']==caption_entities.VERSION:
            extractor=caption_entities.extract
        elif config.get('clean_version')=='clean-v64-terminal-feedback-candidate':
            extractor=terminal_feedback.extract
        elif config.get('clean_version')=='clean-v65-separate-native-captions-candidate':
            extractor=separate_native_captions.extract
        elif config.get('clean_version')=='clean-v66-caption-presence-candidate':
            extractor=caption_presence.extract
        else:
            raise ValueError('Неизвестная версия очистки в рецепте')
    provenance_policy=config.get('provenance_policy')
    if 'provenance_policy' in config and provenance_policy not in {'rsdn-primary-header-v1','rsdn-primary-header-profile-v2','rsdn-primary-header-profile-translation-v3','primary-header-rsdn-habr-v4','primary-source-rsdn-habr-v5','primary-source-rsdn-habr-kontur-v6','primary-source-rsdn-habr-kontur-liveinternet-v7','primary-source-series-v8',LIVEJOURNAL_POLICY}:raise ValueError('Неизвестная политика происхождения')
    previous_provenance='primary-source-series-v8' if provenance_policy==LIVEJOURNAL_POLICY else provenance_policy
    completeness_policy=config.get('completeness_policy')
    if 'completeness_policy' in config:
        if completeness_policy!='explicit-source-cut-v1' or config['clean_version'] not in ('clean-v20-technical-markup-candidate','clean-v21-editorial-roles-candidate','clean-v22-keyboard-chords-candidate','clean-v23-blogspot-uniform-candidate','clean-v24-code-boundaries-candidate','clean-v25-formatted-code-candidate','clean-v26-command-reference-candidate','clean-v27-publisher-roles-candidate','clean-v28-author-credits-candidate','clean-v29-contextual-blocks-candidate','clean-v30-navigation-candidate','clean-v31-text-tables-candidate','clean-v32-signed-inserts-candidate','clean-v33-body-tails-candidate','clean-v34-service-residue-candidate','clean-v35-console-results-candidate','clean-v36-informative-blocks-candidate','clean-v37-mixed-blocks-candidate','clean-v38-rendered-data-candidate','clean-v39-comment-results-candidate','clean-v40-terminal-navigation-candidate','clean-v41-struck-text-candidate','clean-v42-diagnostic-outputs-candidate','clean-v43-blog-residue-candidate','clean-v44-bound-introductions-candidate','clean-v45-bound-struck-text-candidate','clean-v46-article-quotations-candidate','clean-v47-quoted-captions-candidate','clean-v48-article-captions-candidate','clean-v49-caption-credits-candidate','clean-v50-aside-citations-candidate','clean-v51-document-references-candidate','clean-v52-publisher-promotions-candidate','clean-v53-linked-caption-credits-candidate','clean-v54-caption-layouts-candidate','clean-v55-legacy-snob-captions-candidate','clean-v56-figure-caption-normalization-candidate','clean-v57-caption-tables-candidate','clean-v58-norm-extraction-candidate','clean-v59-native-body-repairs-candidate','clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'):
            raise ValueError('Неизвестная политика полноты или несовместимая очистка')
    publication_policy=config.get('publication_policy')
    if 'publication_policy' in config:
        from bench.candidates.publication_policy import POLICY,review as publication_review
        if publication_policy!=POLICY:
            raise ValueError('Неизвестная политика роли публикации')
    primary_text_policy=config.get('primary_text_policy')
    primary_text_hold_statuses=frozenset()
    if 'primary_text_policy' in config:
        from bench.primary_text_type import POLICY as TEXT_POLICY,review as primary_text_review
        from bench.primary_text_type_v2 import POLICY as TEXT_POLICY_V2, review as primary_text_review_v2, REJECT_STATUSES
        primary_text_reject_statuses={'explicit-translation-credit','explicit-webinar-outline'}
        from bench.primary_text_type_v3 import POLICY as TEXT_POLICY_V3, review as primary_text_review_v3, REJECT_STATUSES as V3_REJECT_STATUSES
        from bench.primary_text_type_v4 import POLICY as TEXT_POLICY_V4, review as primary_text_review_v4, REJECT_STATUSES as V4_REJECT_STATUSES
        from bench.primary_text_type_v5 import POLICY as TEXT_POLICY_V5, review as primary_text_review_v5, REJECT_STATUSES as V5_REJECT_STATUSES
        from bench.primary_text_type_v6 import POLICY as TEXT_POLICY_V6, review as primary_text_review_v6, REJECT_STATUSES as V6_REJECT_STATUSES, HOLD_STATUSES as V6_HOLD_STATUSES
        if primary_text_policy==TEXT_POLICY_V6:
            primary_text_review=primary_text_review_v6
            primary_text_reject_statuses=V6_REJECT_STATUSES
            primary_text_hold_statuses=V6_HOLD_STATUSES
        elif primary_text_policy==TEXT_POLICY_V5:
            primary_text_review=primary_text_review_v5
            primary_text_reject_statuses=V5_REJECT_STATUSES
        elif primary_text_policy==TEXT_POLICY_V4:
            primary_text_review=primary_text_review_v4
            primary_text_reject_statuses=V4_REJECT_STATUSES
        elif primary_text_policy==TEXT_POLICY_V3:
            primary_text_review=primary_text_review_v3
            primary_text_reject_statuses=V3_REJECT_STATUSES
        elif primary_text_policy==TEXT_POLICY_V2:
            primary_text_review=primary_text_review_v2
            primary_text_reject_statuses=REJECT_STATUSES
        elif primary_text_policy!=TEXT_POLICY:
            raise ValueError('Неизвестная политика типа первичного текста')
    author_role_policy=config.get('author_role_policy')
    if 'author_role_policy' in config:
        from bench.author_roles import POLICY as AUTHOR_ROLE_POLICY,review as author_role_review
        from bench.author_roles_v2 import POLICY as AUTHOR_ROLE_POLICY_V2,review as author_role_review_v2
        if author_role_policy==AUTHOR_ROLE_POLICY_V2:
            author_role_review=author_role_review_v2
        elif author_role_policy!=AUTHOR_ROLE_POLICY:
            raise ValueError('Неизвестная политика авторских ролей')
    residual_role_policy=config.get('residual_role_policy')
    if 'residual_role_policy' in config:
        from bench.residual_roles import POLICY as ROLE_POLICY,review as residual_role_review
        from bench.residual_roles_v2 import POLICY as ROLE_POLICY_V2,review as residual_role_review_v2
        from bench.residual_roles_v3 import POLICY as ROLE_POLICY_V3,review as residual_role_review_v3
        from bench.residual_roles_v4 import POLICY as ROLE_POLICY_V4,review as residual_role_review_v4
        from bench.residual_roles_v5 import POLICY as ROLE_POLICY_V5,review as residual_role_review_v5
        from bench.residual_roles_v6 import POLICY as ROLE_POLICY_V6,review as residual_role_review_v6
        from bench.residual_roles_v7 import POLICY as ROLE_POLICY_V7,review as residual_role_review_v7
        from bench.residual_roles_v8 import POLICY as ROLE_POLICY_V8,review as residual_role_review_v8
        from bench.residual_roles_v9 import POLICY as ROLE_POLICY_V9,review as residual_role_review_v9
        from bench.residual_roles_v10 import POLICY as ROLE_POLICY_V10,review as residual_role_review_v10
        from bench.residual_roles_v11 import POLICY as ROLE_POLICY_V11,review as residual_role_review_v11
        if residual_role_policy==ROLE_POLICY_V11:
            residual_role_review=residual_role_review_v11
        elif residual_role_policy==ROLE_POLICY_V10:
            residual_role_review=residual_role_review_v10
        elif residual_role_policy==ROLE_POLICY_V9:
            residual_role_review=residual_role_review_v9
        elif residual_role_policy==ROLE_POLICY_V8:
            residual_role_review=residual_role_review_v8
        elif residual_role_policy==ROLE_POLICY_V7:
            residual_role_review=residual_role_review_v7
        elif residual_role_policy==ROLE_POLICY_V6:
            residual_role_review=residual_role_review_v6
        elif residual_role_policy==ROLE_POLICY_V5:
            residual_role_review=residual_role_review_v5
        elif residual_role_policy==ROLE_POLICY_V4:
            residual_role_review=residual_role_review_v4
        elif residual_role_policy==ROLE_POLICY_V3:
            residual_role_review=residual_role_review_v3
        elif residual_role_policy==ROLE_POLICY_V2:
            residual_role_review=residual_role_review_v2
        elif residual_role_policy!=ROLE_POLICY:
            raise ValueError('Неизвестная политика остаточных ролей')
    language_review=None
    if 'language_policy' in config:
        from bench.candidates.language_review import load_review
        language_review=load_review(config['language_policy'])
    limits=config.get('candidate_limits',{})
    if set(limits)-{r['domain'] for r in domains} or any(type(v) is not int or not 1<=v<=config['max_records'] for v in limits.values()):
        raise ValueError('Неверный доменный предел кандидатов')
    index_blocks=config.get('index_blocks',{})
    if (not isinstance(index_blocks,dict) or set(index_blocks)-{r['domain'] for r in domains}
            or any(type(v) is not int or not 1<=v<=config['max_records'] for v in index_blocks.values())):
        raise ValueError('Неверный доменный предел блоков индекса')
    paused=config.get('paused_domains',[])
    if not isinstance(paused,list) or any(not isinstance(host,str) or host not in {r['domain'] for r in domains} for host in paused) or len(set(paused))!=len(paused):
        raise ValueError('Пауза источников должна содержать разные домены из рецепта')
    actual={name:package_version(name) for name in config['dependencies']}
    if actual!=config['dependencies']:raise ValueError('Версии зависимостей не совпадают с рецептом')
    run_dir=work/'cc-rebuild/runs'/datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    run_dir.mkdir(parents=True,exist_ok=False)
    commit=subprocess.run(['git','-C',str(Path(__file__).resolve().parents[2]),'rev-parse','HEAD'],capture_output=True,text=True,check=True).stdout.strip()
    (run_dir/'run.json').write_text(json.dumps(dict(config=config,domains=domains,dependencies=actual,bench_commit=commit,
                                                  max_seconds=max_seconds,max_bytes=max_bytes),ensure_ascii=False,indent=2)+'\n')
    http=HTTP(work/'raw/cc/http-cache',delay=.3,timeout=20)
    docs=[]
    failures=[]
    counts=Counter()
    start=time.monotonic()
    considered=set()
    for domain in domains:
        if domain['domain'] in paused:
            counts['paused_domain:'+domain['domain']]+=1
            continue
        if counts['budget_stop']:break
        for snapshot in sorted(domain['snapshots'].split(';')):
            if time.monotonic()-start>max_seconds or http.bytes>=max_bytes:
                counts['budget_stop']+=1
                break
            if counts['warc_attempts']>=config['max_records']:
                break
            try:
                selected=candidates(http,snapshot,domain['domain'],seed=config['seed'],
                                    max_blocks=index_blocks.get(domain['domain'],config['max_blocks']),path_prefix=domain.get('path_prefix',''))
            except Exception as exc:
                counts['index_error:'+type(exc).__name__]+=1
                print(json.dumps(dict(counts,domain=domain['domain'],snapshot=snapshot)),flush=True)
                continue
            selected=[r for r in selected if re.search(domain['url_pattern'],r['url']) and
                      (not r.get('languages') or 'rus' in r['languages'])]
            for record in selected[:limits.get(domain['domain'],config['candidate_limit'])]:
                if time.monotonic()-start>max_seconds or http.bytes>=max_bytes or counts['warc_attempts']>=config['max_records']:
                    counts['budget_stop']+=1
                    break
                url=canonical(record['url'])
                if url in considered:continue
                considered.add(url)
                counts['warc_attempts']+=1
                try:
                    compressed=http.get(BASE+record['filename'],int(record['offset']),int(record['length']))
                    payload=response_body(compressed)
                    text_type=None
                    if primary_text_policy is not None:
                        text_type=primary_text_review(payload,record['url'])
                        counts['primary_text_type:'+text_type['status']]+=1
                        if text_type['status'] in primary_text_hold_statuses:
                            counts['primary_text_type_review_required']+=1
                            continue
                        if text_type['status'] in primary_text_reject_statuses:
                            continue
                    livejournal=None
                    if provenance_policy==LIVEJOURNAL_POLICY:
                        livejournal=livejournal_source_marker(payload,record['url'])
                        if livejournal['status']!='not-applicable':counts['livejournal_source:'+livejournal['status']]+=1
                        if livejournal['status'] in {'explicit-repost-credit','unresolved-repost-credit'}:continue
                    provenance=rsdn_primary_header(payload,record['url']) if provenance_policy else None
                    if previous_provenance in {'primary-source-rsdn-habr-v5','primary-source-rsdn-habr-kontur-v6','primary-source-rsdn-habr-kontur-liveinternet-v7','primary-source-series-v8'}:
                        origin=habr_source_marker(payload,record['url'])
                        if origin['status'] in {'explicit-translation','explicit-reprint'}:
                            counts['habr_source:'+origin['status']]+=1
                            counts['habr_source_role:'+origin['role']]+=1
                            continue
                    coauthors=None
                    if previous_provenance in {'primary-source-rsdn-habr-kontur-v6','primary-source-rsdn-habr-kontur-liveinternet-v7','primary-source-series-v8'}:
                        origin=kontur_author_origin(payload,record['url'])
                        if origin['status']=='unbound-preview-credit':
                            counts['kontur_unbound_preview_credit']+=1;continue
                        coauthors=kontur_coauthors(payload,record['url'])
                        if coauthors['status']!='not-applicable':counts['kontur_coauthors:'+coauthors['status']]+=1
                    if previous_provenance=='primary-header-rsdn-habr-v4' and habr_translation_marker(payload,record['url'])=='explicit-translation':
                        counts['habr_primary_header_translation']+=1;continue
                    translation=(rsdn_translation_marker(payload,record['url']) if previous_provenance in {'rsdn-primary-header-profile-translation-v3','primary-header-rsdn-habr-v4','primary-source-rsdn-habr-v5','primary-source-rsdn-habr-kontur-v6','primary-source-rsdn-habr-kontur-liveinternet-v7','primary-source-series-v8'}
                                 else provenance['translation_status'] if provenance else None)
                    if translation=='explicit-translation':
                        if provenance['translation_status']!='explicit-translation':counts['primary_header_translation_without_author']+=1
                        counts['primary_header_translation']+=1;continue
                    publication=None
                    if publication_policy is not None:
                        publication=publication_review(payload,record['url'])
                        counts['publication_role:'+publication['status']]+=1
                        if publication['status']=='explicit-advertorial':continue
                    clean,metadata=extractor(payload,record['url'])
                    if config['clean_version'] in {'clean-v45-bound-struck-text-candidate','clean-v46-article-quotations-candidate','clean-v47-quoted-captions-candidate','clean-v48-article-captions-candidate','clean-v49-caption-credits-candidate','clean-v50-aside-citations-candidate','clean-v51-document-references-candidate','clean-v52-publisher-promotions-candidate','clean-v53-linked-caption-credits-candidate','clean-v54-caption-layouts-candidate','clean-v55-legacy-snob-captions-candidate','clean-v56-figure-caption-normalization-candidate','clean-v57-caption-tables-candidate','clean-v58-norm-extraction-candidate','clean-v59-native-body-repairs-candidate','clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'} and (
                            metadata['unresolved_struck_spans'] or metadata['struck_scope_review_required']):
                        counts['unresolved_struck_documents']+=1;continue
                    if config['clean_version'] in {'clean-v46-article-quotations-candidate','clean-v47-quoted-captions-candidate','clean-v48-article-captions-candidate','clean-v49-caption-credits-candidate','clean-v50-aside-citations-candidate','clean-v51-document-references-candidate','clean-v52-publisher-promotions-candidate','clean-v53-linked-caption-credits-candidate','clean-v54-caption-layouts-candidate','clean-v55-legacy-snob-captions-candidate','clean-v56-figure-caption-normalization-candidate','clean-v57-caption-tables-candidate','clean-v58-norm-extraction-candidate','clean-v59-native-body-repairs-candidate','clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if metadata.get('quotation_scope_review_required'):
                            # Цитата и соседняя подпись не дают раннего отказа.
                            # Полный контекст остаётся в содержательной проверке.
                            counts['article_quotation_layout_notes']+=1
                        if metadata.get('unresolved_terminal_article_credits'):
                            counts['article_credit_recovery_unresolved']+=1;continue
                    if config['clean_version'] in {'clean-v47-quoted-captions-candidate','clean-v48-article-captions-candidate','clean-v49-caption-credits-candidate','clean-v50-aside-citations-candidate','clean-v51-document-references-candidate','clean-v52-publisher-promotions-candidate','clean-v53-linked-caption-credits-candidate','clean-v54-caption-layouts-candidate','clean-v55-legacy-snob-captions-candidate','clean-v56-figure-caption-normalization-candidate','clean-v57-caption-tables-candidate','clean-v58-norm-extraction-candidate','clean-v59-native-body-repairs-candidate','clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if metadata.get('quotation_caption_layout_notes'):
                            counts['quotation_caption_layout_notes']+=1
                        if metadata.get('unresolved_quotation_caption_recovery'):
                            counts['quotation_caption_recovery_unresolved']+=1;continue
                    if config['clean_version'] in {'clean-v48-article-captions-candidate','clean-v49-caption-credits-candidate','clean-v50-aside-citations-candidate','clean-v51-document-references-candidate','clean-v52-publisher-promotions-candidate','clean-v53-linked-caption-credits-candidate','clean-v54-caption-layouts-candidate','clean-v55-legacy-snob-captions-candidate','clean-v56-figure-caption-normalization-candidate','clean-v57-caption-tables-candidate','clean-v58-norm-extraction-candidate','clean-v59-native-body-repairs-candidate','clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if metadata.get('article_caption_layout_notes'):
                            counts['article_caption_layout_notes']+=1
                        if metadata.get('unresolved_article_caption_recovery'):
                            counts['article_caption_recovery_unresolved']+=1;continue
                    if config['clean_version'] in {'clean-v49-caption-credits-candidate','clean-v50-aside-citations-candidate','clean-v51-document-references-candidate','clean-v52-publisher-promotions-candidate','clean-v53-linked-caption-credits-candidate','clean-v54-caption-layouts-candidate','clean-v55-legacy-snob-captions-candidate','clean-v56-figure-caption-normalization-candidate','clean-v57-caption-tables-candidate','clean-v58-norm-extraction-candidate','clean-v59-native-body-repairs-candidate','clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if metadata.get('caption_credit_layout_notes'):
                            counts['caption_credit_layout_notes']+=1
                        if metadata.get('unresolved_caption_credit_cleanup'):
                            counts['caption_credit_cleanup_unresolved']+=1;continue
                    if config['clean_version'] in {'clean-v50-aside-citations-candidate','clean-v51-document-references-candidate','clean-v52-publisher-promotions-candidate','clean-v53-linked-caption-credits-candidate','clean-v54-caption-layouts-candidate','clean-v55-legacy-snob-captions-candidate','clean-v56-figure-caption-normalization-candidate','clean-v57-caption-tables-candidate','clean-v58-norm-extraction-candidate','clean-v59-native-body-repairs-candidate','clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if metadata.get('aside_citation_layout_notes'):
                            counts['aside_citation_layout_notes']+=1
                        if metadata.get('unresolved_aside_citation_recovery'):
                            counts['aside_citation_recovery_unresolved']+=1;continue
                    if config['clean_version'] in {'clean-v51-document-references-candidate','clean-v52-publisher-promotions-candidate','clean-v53-linked-caption-credits-candidate','clean-v54-caption-layouts-candidate','clean-v55-legacy-snob-captions-candidate','clean-v56-figure-caption-normalization-candidate','clean-v57-caption-tables-candidate','clean-v58-norm-extraction-candidate','clean-v59-native-body-repairs-candidate','clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if metadata.get('document_reference_layout_notes'):
                            counts['document_reference_layout_notes']+=1
                        if metadata.get('unresolved_document_reference_recovery'):
                            counts['document_reference_recovery_unresolved']+=1;continue
                    if config['clean_version'] in {'clean-v52-publisher-promotions-candidate','clean-v53-linked-caption-credits-candidate','clean-v54-caption-layouts-candidate','clean-v55-legacy-snob-captions-candidate','clean-v56-figure-caption-normalization-candidate','clean-v57-caption-tables-candidate','clean-v58-norm-extraction-candidate','clean-v59-native-body-repairs-candidate','clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if metadata.get('unresolved_publisher_promotion_cleanup'):
                            counts['publisher_promotion_cleanup_unresolved']+=1;continue
                    if config['clean_version'] in {'clean-v53-linked-caption-credits-candidate','clean-v54-caption-layouts-candidate','clean-v55-legacy-snob-captions-candidate','clean-v56-figure-caption-normalization-candidate','clean-v57-caption-tables-candidate','clean-v58-norm-extraction-candidate','clean-v59-native-body-repairs-candidate','clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if metadata.get('linked_caption_credit_layout_notes'):
                            counts['linked_caption_credit_layout_notes']+=1
                        if metadata.get('unresolved_linked_caption_credit_cleanup'):
                            counts['linked_caption_credit_cleanup_unresolved']+=1;continue
                    if config['clean_version'] in {'clean-v54-caption-layouts-candidate','clean-v55-legacy-snob-captions-candidate','clean-v56-figure-caption-normalization-candidate','clean-v57-caption-tables-candidate','clean-v58-norm-extraction-candidate','clean-v59-native-body-repairs-candidate','clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if metadata.get('caption_layout_notes'):
                            counts['caption_layout_notes']+=1
                        if metadata.get('unresolved_caption_layout_recovery'):
                            counts['caption_layout_recovery_unresolved']+=1;continue
                    if config['clean_version'] in {'clean-v55-legacy-snob-captions-candidate','clean-v56-figure-caption-normalization-candidate','clean-v57-caption-tables-candidate','clean-v58-norm-extraction-candidate','clean-v59-native-body-repairs-candidate','clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if metadata.get('legacy_snob_caption_layout_notes'):
                            counts['legacy_snob_caption_layout_notes']+=1
                        if metadata.get('unresolved_legacy_snob_caption_recovery'):
                            counts['legacy_snob_caption_recovery_unresolved']+=1;continue
                    if config['clean_version'] in {'clean-v57-caption-tables-candidate','clean-v58-norm-extraction-candidate','clean-v59-native-body-repairs-candidate','clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if metadata.get('caption_table_layout_notes'):
                            counts['caption_table_layout_notes']+=1
                        if metadata.get('unresolved_caption_table_recovery'):
                            counts['caption_table_recovery_unresolved']+=1;continue
                    if config['clean_version'] in {'clean-v58-norm-extraction-candidate','clean-v59-native-body-repairs-candidate','clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if any(type(metadata.get(k)) is not int or metadata[k]<0
                               for k in norm_extraction.RECOVERY_FLAGS):
                            counts['norm_extraction_metadata_incomplete']+=1;continue
                        blocked=[k for k in norm_extraction.RECOVERY_FLAGS if metadata[k]]
                        if blocked:
                            for key in blocked:counts[key]+=1
                            continue
                        for key in norm_extraction.REPAIR_COUNTERS:
                            if metadata.get(key):counts[key]+=metadata[key]
                    if config['clean_version'] in {'clean-v59-native-body-repairs-candidate','clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if any(type(metadata.get(k)) is not int or metadata[k]<0
                               for k in native_body_repairs.RECOVERY_FLAGS):
                            counts['native_body_repairs_metadata_incomplete']+=1;continue
                        if metadata['unresolved_native_body_repairs']:
                            counts['unresolved_native_body_repairs']+=1;continue
                        for key in native_body_repairs.COUNTERS:
                            if metadata.get(key):counts[key]+=metadata[key]
                    if config['clean_version'] in {'clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if any(type(metadata.get(k)) is not int or metadata[k]<0
                               for k in reviewed_body_repairs.RECOVERY_FLAGS):
                            counts['reviewed_body_repairs_metadata_incomplete']+=1;continue
                        if metadata['unresolved_reviewed_body_repairs']:
                            counts['unresolved_reviewed_body_repairs']+=1;continue
                        for key in reviewed_body_repairs.COUNTERS:
                            if metadata.get(key):counts[key]+=metadata[key]
                    if config['clean_version'] in {'clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if any(type(metadata.get(k)) is not int or metadata[k]<0
                               for k in (*body_completion.RECOVERY_FLAGS, *body_completion.COUNTERS)):
                            counts['body_completion_metadata_incomplete']+=1;continue
                        if metadata['unresolved_body_completion']:
                            counts['unresolved_body_completion']+=1;continue
                        for key in body_completion.COUNTERS:
                            if metadata[key]:counts[key]+=metadata[key]
                    if config['clean_version'] in {'clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if any(type(metadata.get(k)) is not int or metadata[k]<0
                               for k in (*fotorama_captions.RECOVERY_FLAGS, *fotorama_captions.COUNTERS)):
                            counts['fotorama_captions_metadata_incomplete']+=1;continue
                        if metadata['unresolved_fotorama_captions']:
                            counts['unresolved_fotorama_captions']+=1;continue
                        for key in fotorama_captions.COUNTERS:
                            if metadata[key]:counts[key]+=metadata[key]
                    if config.get('clean_version') in {'clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if any(type(metadata.get(k)) is not int or metadata[k]<0
                               for k in (*terminal_feedback.RECOVERY_FLAGS, *terminal_feedback.COUNTERS)):
                            counts['terminal_feedback_metadata_incomplete']+=1;continue
                        if metadata['unresolved_terminal_feedback']:
                            counts['unresolved_terminal_feedback']+=1;continue
                        for key in terminal_feedback.COUNTERS:
                            if metadata[key]:counts[key]+=metadata[key]
                    if config.get('clean_version') in {'clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'}:
                        if any(type(metadata.get(k)) is not int or metadata[k]<0
                               for k in (*separate_native_captions.RECOVERY_FLAGS, *separate_native_captions.COUNTERS)):
                            counts['separate_native_captions_metadata_incomplete']+=1;continue
                        if metadata['unresolved_separate_native_captions']:
                            counts['unresolved_separate_native_captions']+=1;continue
                        for key in separate_native_captions.COUNTERS:
                            if metadata[key]:counts[key]+=metadata[key]
                    author_roles=None
                    if author_role_policy is not None:
                        author_roles=author_role_review(payload,record['url'],metadata=metadata,extracted_raw=clean.raw)
                        counts['author_roles:'+author_roles['status']]+=1
                        counts['author_roles_reason:'+author_roles['reason']]+=1
                        if author_roles['status']=='review-required':continue
                    if completeness_policy is not None:
                        markers=metadata.get('source_incomplete_markers')
                        if not isinstance(markers,list) or any(not isinstance(m,str) or not m.strip() for m in markers):
                            raise ValueError('Нет корректной диагностики полноты источника')
                        if markers:
                            counts['incomplete_source']+=1
                            for marker in set(markers):counts['incomplete_source:'+marker]+=1
                            continue
                    if previous_provenance in {'primary-source-rsdn-habr-kontur-liveinternet-v7','primary-source-series-v8'}:
                        marker=liveinternet_series_source_marker if previous_provenance=='primary-source-series-v8' else liveinternet_source_marker
                        origin=marker(payload,record['url'],extracted_raw=clean.raw)
                        if origin['status']!='not-applicable':counts['liveinternet_source:'+origin['status']]+=1
                        if origin['status'] in {'explicit-reprint','extracted-comment'}:
                            counts['liveinternet_source_role:'+origin['role']]+=1;continue
                    residual=None
                    if residual_role_policy is not None:
                        residual=residual_role_review(payload,record['url'],extracted_raw=clean.raw,author=metadata.get('author') or '')
                        counts['residual_role:'+residual['status']]+=1
                        for role in {finding['role'] for finding in residual['findings']}:
                            counts['residual_role:'+role]+=1
                        if residual['status'] in {'explicit-residue','review-required'}:continue
                    author=author_identity(record['url'],metadata)
                    if config['clean_version'] in {'clean-v23-blogspot-uniform-candidate','clean-v24-code-boundaries-candidate','clean-v25-formatted-code-candidate','clean-v26-command-reference-candidate','clean-v27-publisher-roles-candidate','clean-v28-author-credits-candidate','clean-v29-contextual-blocks-candidate','clean-v30-navigation-candidate','clean-v31-text-tables-candidate','clean-v32-signed-inserts-candidate','clean-v33-body-tails-candidate','clean-v34-service-residue-candidate','clean-v35-console-results-candidate','clean-v36-informative-blocks-candidate','clean-v37-mixed-blocks-candidate','clean-v38-rendered-data-candidate','clean-v39-comment-results-candidate','clean-v40-terminal-navigation-candidate','clean-v41-struck-text-candidate','clean-v42-diagnostic-outputs-candidate','clean-v43-blog-residue-candidate','clean-v44-bound-introductions-candidate','clean-v45-bound-struck-text-candidate','clean-v46-article-quotations-candidate','clean-v47-quoted-captions-candidate','clean-v48-article-captions-candidate','clean-v49-caption-credits-candidate','clean-v50-aside-citations-candidate','clean-v51-document-references-candidate','clean-v52-publisher-promotions-candidate','clean-v53-linked-caption-credits-candidate','clean-v54-caption-layouts-candidate','clean-v55-legacy-snob-captions-candidate','clean-v56-figure-caption-normalization-candidate','clean-v57-caption-tables-candidate','clean-v58-norm-extraction-candidate','clean-v59-native-body-repairs-candidate','clean-v60-reviewed-body-repairs-candidate','clean-v61-body-completion-candidate','clean-v62-fotorama-captions-candidate','clean-v63-caption-entities-candidate','clean-v64-terminal-feedback-candidate','clean-v65-separate-native-captions-candidate','clean-v66-caption-presence-candidate'} and (urlsplit(record['url']).hostname or '').endswith('.blogspot.com') and metadata['unresolved_blogspot_posts']:
                        counts['blogspot_unbound_primary_post']+=1;continue
                    members=None;profile_keys=[];member_method=None
                    if provenance and provenance['author_status']!='not-applicable':
                        members=sorted({author_identity(record['url'],{'author':a}) for a in provenance['authors']}) or ['domain:rsdn.org']
                        author='; '.join(members)
                        counts['author_provenance:'+provenance['author_status']]+=1
                        if previous_provenance in {'rsdn-primary-header-profile-v2','rsdn-primary-header-profile-translation-v3','primary-header-rsdn-habr-v4','primary-source-rsdn-habr-v5','primary-source-rsdn-habr-kontur-v6','primary-source-rsdn-habr-kontur-liveinternet-v7','primary-source-series-v8'}:
                            profile_keys=rsdn_profile_constraints(payload,record['url'])
                            if profile_keys:counts['profile_constrained_documents']+=1
                    elif coauthors and coauthors['status']=='explicit-coauthors':
                        members=sorted({author_identity(record['url'],{'author':a}) for a in coauthors['authors']})
                        author='; '.join(members)
                    if members is not None:
                        member_method=provenance_policy+':'+(coauthors['status'] if coauthors and coauthors['status']=='explicit-coauthors' else provenance['author_status'])
                    if author_roles is not None:
                        if author_roles['author_quota_keys'] and not profile_keys:
                            counts['profile_constrained_documents']+=1
                        profile_keys=sorted(set(profile_keys)|set(author_roles['author_quota_keys']))
                        if author_roles['authors'] is not None:
                            role_members=sorted({author_identity(record['url'],{'author':a}) for a in author_roles['authors']})
                            if role_members!=members:
                                member_method=author_role_policy+':'+author_roles['reason']
                            members=role_members
                            author='; '.join(members)
                    if metadata_exclusion(author):
                        counts['metadata_spam']+=1;continue
                    features=text_features(clean.norm)
                    if not config['min_words']<=features['words']<=config['max_words'] or features['cyrillic']<config['min_cyrillic']:
                        counts['filter']+=1;continue
                    if re.search(r'(?i)(перевод\s*[:—]|перев[её]л[а]?\s*[:—]|перепечатано)',clean.raw):
                        counts['translation_or_reprint']+=1;continue
                    language=None
                    if language_review is not None:
                        language=language_review.check(clean.norm)
                        counts['language:'+language['language']]+=1
                        if language['review_required']:
                            counts['language_review_required']+=1;continue
                    rid=hashlib.sha256((snapshot+'\0'+record['url']).encode()).hexdigest()[:24]
                    folder=work/'cc-rebuild'/snapshot/domain['domain']
                    folder.mkdir(parents=True,exist_ok=True)
                    path,raw_path=folder/(rid+'.md'),folder/(rid+'.raw.md')
                    path.write_text(clean.norm);raw_path.write_text(clean.raw)
                    doc=dict(id=rid,url=url,snapshot=snapshot,domain=domain['domain'],
                                     subgenre=domain['subgenre'],author=author,
                                     sha256=hashlib.sha256(path.read_bytes()).hexdigest(),text=clean.norm,
                                     raw_sha256=hashlib.sha256(raw_path.read_bytes()).hexdigest(),
                                     path=str(path),raw_path=str(raw_path),record=record,
                                     warc_sha256=hashlib.sha256(compressed).hexdigest(),author_method=metadata.get('author_method'))
                    if members is not None:doc.update(authors=members,author_method=member_method)
                    if profile_keys:doc['author_quota_keys']=profile_keys
                    if author_roles is not None:doc['author_role_review']=author_roles
                    if config['clean_version']!=VERSION:
                        doc.update(clean_version=config['clean_version'],extraction_metadata=metadata)
                    if language is not None:doc['language_review']=language
                    if publication is not None:doc['publication_review']=publication
                    if text_type is not None:doc['primary_text_review']=text_type
                    if residual is not None:doc['residual_role_review']=residual
                    if livejournal is not None and livejournal['status']!='not-applicable':doc['livejournal_source_review']=livejournal
                    docs.append(doc)
                    counts['accepted']+=1
                except Exception as exc:
                    counts['error:'+type(exc).__name__]+=1
                    failures.append(dict(domain=domain['domain'],snapshot=snapshot,record=record,
                                         error=type(exc).__name__,http_status=getattr(exc,'code',None)))
            print(json.dumps(dict(counts,domain=domain['domain'],snapshot=snapshot,bytes=http.bytes)),flush=True)
    unique,duplicates=deduplicate(docs,config['dedup_threshold'])
    selected=quota(unique,seed=config['seed'],target=config['target'],subgenres=config['subgenres'],
                   domain_cap=config['domain_cap'],author_cap=config['author_cap'])
    groups=group_hashes(selected)
    output=work/'cc-rebuild'
    output.mkdir(parents=True,exist_ok=True)
    # Только локальный промежуточный реестр; не публикуется вместе с агрегатами.
    (output/'selected.json').write_text(json.dumps([{k:v for k,v in d.items() if k!='text'} for d in selected],ensure_ascii=False,indent=2)+'\n')
    (output/'failures.json').write_text(json.dumps(failures,ensure_ascii=False,indent=2)+'\n')
    complete=len(selected)==config['target'] and not counts['budget_stop'] and not any(k.startswith(('index_error:','error:')) for k in counts)
    version_fields={} if config['clean_version']==VERSION else dict(clean_version=config['clean_version'])
    if completeness_policy is not None:version_fields['completeness_policy']=completeness_policy
    if publication_policy is not None:version_fields['publication_policy']=publication_policy
    if primary_text_policy is not None:version_fields['primary_text_policy']=primary_text_policy
    if residual_role_policy is not None:version_fields['residual_role_policy']=residual_role_policy
    if language_review is not None:version_fields['language_review']=language_review.fingerprint
    (output/'summary.json').write_text(json.dumps(dict(counts,unique=len(unique),selected=len(selected),duplicates=len(duplicates),
                                                    elapsed_seconds=round(time.monotonic()-start,2),transferred_bytes=http.bytes,requests=http.requests,
                                                    target_met=len(selected)==config['target'],complete=complete,**version_fields),ensure_ascii=False,indent=2)+'\n')
    import shutil
    shutil.copyfile(output/'selected.json',run_dir/'selected.json')
    shutil.copyfile(output/'summary.json',run_dir/'summary.json')
    shutil.copyfile(output/'failures.json',run_dir/'failures.json')
    return groups


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--recipe-dir',type=Path,required=True)
    parser.add_argument('--work-dir',type=Path,required=True)
    parser.add_argument('--output-groups',type=Path,required=True)
    parser.add_argument('--max-seconds',type=int,default=14400)
    args=parser.parse_args()
    config=json.loads((args.recipe_dir/'config.json').read_text())
    with (args.recipe_dir/'domains.csv').open(newline='') as f:domains=list(csv.DictReader(f))
    result=build(config,domains,args.work_dir,max_seconds=args.max_seconds)
    args.output_groups.parent.mkdir(parents=True,exist_ok=True)
    with args.output_groups.open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=['domain','snapshot','subgenre','documents','sha256'],lineterminator='\n')
        writer.writeheader();writer.writerows(result)
    print(json.dumps({'group_count':len(result),'documents':sum(r['documents'] for r in result)}))

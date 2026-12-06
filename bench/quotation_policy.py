"""Область новой политики: старые вызовы очистки сохраняют прежнее поведение.

Контекст ограничен одним извлечением и не меняет режим соседнего потока.
Это позволяет согласовать уже существующие ступени очистки без нового
параметра у каждой промежуточной функции.
"""
from contextlib import contextmanager
from contextvars import ContextVar

_RETAIN = ContextVar('retain_article_quotations', default=False)


def retaining_quotations():
    return _RETAIN.get()


@contextmanager
def article_quotations():
    token = _RETAIN.set(True)
    try:
        yield
    finally:
        _RETAIN.reset(token)


def quote_figure(node):
    """Только цитата с её подписью; иллюстрации и смешанные figure отдельно."""
    return (node.tag == 'figure' and bool(node.xpath('./blockquote'))
            and all(child.tag in {'blockquote', 'figcaption', 'cite'} for child in node)
            and not (node.text or '').strip()
            and not node.xpath('.//img|.//video|.//audio|.//iframe|.//object'))


def retained_role(node):
    if not retaining_quotations():
        return False
    return (node.tag == 'blockquote' or node.tag == 'figure' and bool(node.xpath('.//blockquote'))
            or node.tag == 'figcaption' and node.getparent() is not None
            and quote_figure(node.getparent()))

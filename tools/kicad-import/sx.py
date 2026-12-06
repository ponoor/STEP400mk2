"""Minimal S-expression reader/writer for KiCad files (no dependencies)."""
import re

_tok = re.compile(r'\(|\)|"(?:[^"\\]|\\.)*"|[^\s()"]+')
_esc = {'n': '\n', 't': '\t'}


class Sym(str):
    """Unquoted token (keyword or number). Plain str = quoted string."""


def parse(text):
    stack = [[]]
    for m in _tok.finditer(text):
        t = m.group(0)
        if t == '(':
            stack.append([])
        elif t == ')':
            node = stack.pop()
            stack[-1].append(node)
        elif t[0] == '"':
            s = t[1:-1]
            if '\\' in s:
                s = re.sub(r'\\(.)', lambda mm: _esc.get(mm.group(1), mm.group(1)), s)
            stack[-1].append(s)
        else:
            stack[-1].append(Sym(t))
    return stack[0][0]


def load(path):
    with open(path, encoding='utf-8') as f:
        return parse(f.read())


def kids(node, name):
    return [c for c in node[1:] if isinstance(c, list) and c and c[0] == name]


def kid(node, name):
    for c in node[1:]:
        if isinstance(c, list) and c and c[0] == name:
            return c
    return None


def walk(node, name):
    if isinstance(node, list):
        if node and node[0] == name:
            yield node
        for c in node[1:]:
            yield from walk(c, name)


def prop(node, key):
    for p in kids(node, 'property'):
        if p[1] == key:
            return p[2]
    return None


def fmt_num(v):
    s = ('%.6f' % v).rstrip('0').rstrip('.')
    return '0' if s in ('-0', '') else s


def _q(s):
    return '"' + s.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n') + '"'


def ser(node, ind=0):
    """Serialize back to KiCad-style text (tabs, one child list per line)."""
    if not isinstance(node, list):
        return str(node) if isinstance(node, Sym) else _q(node)
    head = str(node[0])
    if all(not isinstance(c, list) for c in node[1:]):
        return '(' + ' '.join([head] + [ser(c) for c in node[1:]]) + ')'
    out = '(' + head
    for c in node[1:]:
        if isinstance(c, list):
            out += '\n' + '\t' * (ind + 1) + ser(c, ind + 1)
        else:
            out += ' ' + ser(c)
    return out + '\n' + '\t' * ind + ')'

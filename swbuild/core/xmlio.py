# pyright: strict

"""Lossless XML DOM for Stormworks files.

The game writes XML that a strict parser rejects: attribute names may start
with a digit (``00="1"``), attribute values may contain raw newlines and tabs,
and the same attribute name may repeat. This DOM stores attribute text raw
(entities undecoded), the quote character, and the whitespace around each
attribute, so ``emit(parse(text)) == text`` for game-like files.

Escaping, when this module writes a new attribute, follows the game: ``&``,
``<``, ``>``, and the quote character become entities. Newlines stay raw.
A value that contains ``"`` and no ``'`` is quoted with ``'``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from swbuild.core._assert import assert_never


def _attrs() -> list[Attr]:
    return []


def _nodes() -> list[Node]:
    return []


class XmlError(Exception):
    """A parse failure, with a 1-based line and column."""

    def __init__(self, message: str, line: int, column: int) -> None:
        self.line = line
        self.column = column
        super().__init__(f"XML error at line {line}, column {column}: {message}")


@dataclass
class Attr:
    """One attribute, including the bytes that surround its value."""

    name: str
    raw: str
    pre: str
    eq: str
    quote: str


@dataclass
class Text:
    """Character data, entities left undecoded."""

    data: str


@dataclass
class Comment:
    """The inside of ``<!-- ... -->``."""

    data: str


@dataclass
class Markup:
    """A processing instruction, declaration, doctype, or CDATA block, raw."""

    data: str


@dataclass
class Element:
    """An element. Empty elements remember whether they were self-closing."""

    name: str
    attrs: list[Attr] = field(default_factory=_attrs)
    children: list[Node] = field(default_factory=_nodes)
    self_closing: bool = False
    tail: str = ""
    close_pre: str = ""
    close_tail: str = ""

    def attr(self, name: str) -> str | None:
        """Decoded value of the first attribute named ``name``."""
        for item in self.attrs:
            if item.name == name:
                return unescape(item.raw)
        return None

    def attr_raw(self, name: str) -> str | None:
        """Raw (still escaped) value of the first attribute named ``name``."""
        for item in self.attrs:
            if item.name == name:
                return item.raw
        return None

    def set_attr(self, name: str, value: str) -> None:
        """Set or append an attribute. ``value`` is escaped."""
        made = _new_attr(name, value)
        for item in self.attrs:
            if item.name == name:
                item.raw = made.raw
                item.quote = made.quote
                return
        self.attrs.append(made)

    def push_attr(self, name: str, value: str) -> None:
        """Append an attribute even when the name already exists."""
        self.attrs.append(_new_attr(name, value))

    def elements(self) -> list[Element]:
        """Child elements, skipping text, comments, and markup."""
        found: list[Element] = []
        for node in self.children:
            if isinstance(node, Element):
                found.append(node)
        return found

    def child(self, name: str) -> Element | None:
        """The first child element with this tag, or None."""
        for node in self.elements():
            if node.name == name:
                return node
        return None

    def children_named(self, name: str) -> list[Element]:
        """Every child element with this tag, in order."""
        return [node for node in self.elements() if node.name == name]


Node = Text | Comment | Markup | Element


@dataclass
class Document:
    """A document: optional prolog, one root, optional epilog."""

    prolog: list[Node] = field(default_factory=_nodes)
    root: Element = field(default_factory=lambda: Element(name=""))
    epilog: list[Node] = field(default_factory=_nodes)

    def to_string(self) -> str:
        """Emit the document using the stored quotes and whitespace."""
        return emit(self)


def unescape(raw: str) -> str:
    """Decode ``&amp;`` ``&lt;`` ``&gt;`` ``&quot;`` ``&apos;`` and numeric entities."""
    if "&" not in raw:
        return raw
    out: list[str] = []
    rest = raw
    while True:
        index = rest.find("&")
        if index < 0:
            out.append(rest)
            break
        out.append(rest[:index])
        rest = rest[index:]
        end = rest.find(";")
        if end < 0:
            out.append(rest)
            break
        ent = rest[1:end]
        ch = _entity_char(ent)
        if ch is None:
            out.append("&")
            rest = rest[1:]
            continue
        out.append(ch)
        rest = rest[end + 1 :]
    return "".join(out)


def escape_attr(value: str, quote: str) -> str:
    """Escape an attribute value. Newlines and tabs are left raw."""
    out: list[str] = []
    for ch in value:
        if ch == "&":
            out.append("&amp;")
        elif ch == "<":
            out.append("&lt;")
        elif ch == ">":
            out.append("&gt;")
        elif ch == '"' and quote == '"':
            out.append("&quot;")
        elif ch == "'" and quote == "'":
            out.append("&apos;")
        else:
            out.append(ch)
    return "".join(out)


def escape_text(value: str) -> str:
    """Escape ``&``, ``<``, and ``>`` in character data."""
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def quote_for(value: str) -> str:
    """Prefer ``'`` when the value contains ``"`` and no ``'``."""
    if '"' in value and "'" not in value:
        return "'"
    return '"'


def parse(text: str) -> Document:
    """Parse ``text``. Raises ``XmlError`` if the document is not well-formed enough to emit."""
    parser = _Parser(text)
    nodes = parser.nodes(top=True)
    document = Document()
    seen_root = False
    for node in nodes:
        if isinstance(node, Element) and not seen_root:
            document.root = node
            seen_root = True
            continue
        if isinstance(node, Element):
            raise XmlError("more than one root element", 1, 1)
        if seen_root:
            document.epilog.append(node)
        else:
            document.prolog.append(node)
    if not seen_root:
        raise XmlError("no root element", 1, 1)
    return document


def emit(document: Document) -> str:
    """Serialize ``document`` without normalizing quotes, names, or whitespace."""
    parts: list[str] = []
    for node in document.prolog:
        parts.append(_emit_node(node))
    parts.append(_emit_element(document.root))
    for node in document.epilog:
        parts.append(_emit_node(node))
    return "".join(parts)


def element(name: str, self_closing: bool = True) -> Element:
    """An element with no attributes. Empty elements are self-closing by default."""
    return Element(name=name, self_closing=self_closing)


def declaration() -> Markup:
    """The declaration writers emit for files this library creates."""
    return Markup('<?xml version="1.0" encoding="UTF-8"?>')


def _new_attr(name: str, value: str) -> Attr:
    quote = quote_for(value)
    return Attr(name=name, raw=escape_attr(value, quote), pre=" ", eq="=", quote=quote)


def _entity_char(ent: str) -> str | None:
    if ent == "amp":
        return "&"
    if ent == "lt":
        return "<"
    if ent == "gt":
        return ">"
    if ent == "quot":
        return '"'
    if ent == "apos":
        return "'"
    if ent.startswith("#x") or ent.startswith("#X"):
        try:
            code = int(ent[2:], 16)
        except ValueError:
            return None
        return _chr_or_none(code)
    if ent.startswith("#"):
        try:
            code = int(ent[1:])
        except ValueError:
            return None
        return _chr_or_none(code)
    return None


def _chr_or_none(code: int) -> str | None:
    if code < 0 or code > 0x10FFFF:
        return None
    try:
        return chr(code)
    except ValueError:
        return None


def _emit_node(node: Node) -> str:
    match node:
        case Element() as element:
            return _emit_element(element)
        case Text() as text:
            return text.data
        case Comment() as comment:
            return "<!--" + comment.data + "-->"
        case Markup() as markup:
            return markup.data
        case _ as unreachable:
            assert_never(unreachable)


def _emit_element(node: Element) -> str:
    parts: list[str] = ["<", node.name]
    for attr in node.attrs:
        parts.append(attr.pre)
        parts.append(attr.name)
        parts.append(attr.eq)
        parts.append(attr.quote)
        parts.append(attr.raw)
        parts.append(attr.quote)
    parts.append(node.tail)
    if not node.children and node.self_closing:
        parts.append("/>")
        return "".join(parts)
    parts.append(">")
    for child in node.children:
        parts.append(_emit_node(child))
    parts.append("</")
    parts.append(node.close_pre)
    parts.append(node.name)
    parts.append(node.close_tail)
    parts.append(">")
    return "".join(parts)


class _Parser:
    def __init__(self, text: str) -> None:
        self._s = text
        self._n = len(text)
        self._i = 0

    def _error(self, message: str) -> XmlError:
        before = self._s[: self._i]
        line = before.count("\n") + 1
        last = before.rfind("\n")
        column = self._i - (last + 1) + 1 if last >= 0 else self._i + 1
        return XmlError(message, line, column)

    def _starts(self, prefix: str) -> bool:
        return self._s.startswith(prefix, self._i)

    def _take_until(self, end: str) -> str:
        found = self._s.find(end, self._i)
        if found < 0:
            raise self._error(f"missing `{end}`")
        raw = self._s[self._i : found]
        self._i = found + len(end)
        return raw

    def _ws(self) -> str:
        start = self._i
        while self._i < self._n and self._s[self._i] in " \t\r\n":
            self._i += 1
        return self._s[start : self._i]

    def _name(self) -> str:
        start = self._i
        while self._i < self._n:
            ch = self._s[self._i]
            if ch in " \t\r\n=></\"'":
                break
            self._i += 1
        if start == self._i:
            raise self._error("expected a name")
        return self._s[start : self._i]

    def nodes(self, top: bool) -> list[Node]:
        """Parse nodes until a closing tag, or until the end when ``top`` is set."""
        out: list[Node] = []
        while True:
            if self._i >= self._n:
                if top:
                    return out
                raise self._error("unexpected end of input")
            if self._starts("</"):
                if top:
                    raise self._error("unexpected closing tag")
                return out
            if self._starts("<!--"):
                self._i += 4
                out.append(Comment(self._take_until("-->")))
                continue
            if self._starts("<![CDATA["):
                start = self._i
                self._i += 9
                self._take_until("]]>")
                out.append(Markup(self._s[start : self._i]))
                continue
            if self._starts("<?"):
                start = self._i
                self._i += 2
                self._take_until("?>")
                out.append(Markup(self._s[start : self._i]))
                continue
            if self._starts("<!"):
                start = self._i
                self._i += 2
                self._take_until(">")
                out.append(Markup(self._s[start : self._i]))
                continue
            if self._starts("<"):
                out.append(self._element())
                continue
            start = self._i
            while self._i < self._n and self._s[self._i] != "<":
                self._i += 1
            out.append(Text(self._s[start : self._i]))

    def _element(self) -> Element:
        self._i += 1
        name = self._name()
        node = Element(name=name)
        while True:
            pre = self._ws()
            if self._starts("/>"):
                node.tail = pre
                node.self_closing = True
                self._i += 2
                return node
            if self._starts(">"):
                node.tail = pre
                self._i += 1
                break
            if pre == "" and node.attrs:
                raise self._error("expected whitespace between attributes")
            attr_name = self._name()
            eq_start = self._i
            self._ws()
            if not self._starts("="):
                raise self._error(f"expected `=` after attribute `{attr_name}`")
            self._i += 1
            self._ws()
            eq = self._s[eq_start : self._i]
            if self._i >= self._n:
                raise self._error("unexpected end of input")
            quote = self._s[self._i]
            if quote not in "\"'":
                raise self._error("expected a quoted attribute value")
            self._i += 1
            raw = self._take_until(quote)
            node.attrs.append(Attr(name=attr_name, raw=raw, pre=pre, eq=eq, quote=quote))
        node.children = self.nodes(top=False)
        self._i += 2
        node.close_pre = self._ws()
        close = self._name()
        if close != node.name:
            raise self._error(f"closing tag `{close}` does not match `{node.name}`")
        node.close_tail = self._ws()
        if not self._starts(">"):
            raise self._error("expected `>`")
        self._i += 1
        return node

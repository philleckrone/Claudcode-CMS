# -*- coding: utf-8 -*-
# Made by CMS\tools\make_mexico_quotes.py from CMS\quotation_examiner\quotation_examiner.py.
# Do not edit: change the Quotation Examiner and rerun the script.
import checking
import os
import re
import bisect
import sys
import traceback
import unicodedata
import xml.etree.ElementTree as ET

# Optional helper from the cms folder (ptx_goto.py): makes the references in
# the HTML report clickable. Without it the references stay plain text.
try:
    import ptx_goto as _ptx_goto
except Exception:
    _ptx_goto = None
_links_on = False

def _shared_report_path(directory, name):
    # Reports go to <project>\shared\Reports, which Send/Receive shares with
    # the team. An old copy left in the project folder is removed.
    def _p(path):
        return path.encode('mbcs') if isinstance(path, type(u'')) else path
    reports = os.path.join(directory, u'shared', u'Reports')
    try:
        if not os.path.isdir(_p(reports)):
            os.makedirs(_p(reports))
    except Exception:
        return os.path.join(directory, name)
    old = os.path.join(directory, name)
    try:
        if os.path.isfile(_p(old)):
            os.remove(_p(old))
    except Exception:
        pass
    return os.path.join(reports, name)

def _goto(ref):
    return _ptx_goto.target(ref) if _links_on else None

def _ref_link(ref_html, tgt):
    return _ptx_goto.link(ref_html, tgt) if _links_on and tgt else ref_html

# ---------------------------------------------------------------------------
# Option guards
# ---------------------------------------------------------------------------

def _to_unicode(v):
    if isinstance(v, type(u'')):
        return v
    if not isinstance(v, bytes):
        # Paratext injects numeric-looking option defaults (e.g. MaxExamples)
        # as an int rather than a string, despite cms.md documenting all
        # options as strings.
        return unicode(v)
    try:
        return v.decode('utf-8')
    except UnicodeDecodeError:
        return v.decode('mbcs')

try:
    QuoteCharacters
except NameError:
    # Matches quotation_examiner.cms's own \optionDefault exactly. Built
    # with unichr() rather than literal non-ASCII characters -- see
    # feedback_cms_py_source_ascii_only in project memory (this literal
    # was previously typed directly and is the one code path that had
    # never actually been exercised by any real Paratext run before it was
    # found to be a suspect, though ultimately not proven, contributor to
    # a live corruption bug; kept ASCII-only now regardless, on principle).
    QuoteCharacters = u' '.join([
        u'"', u"'", unichr(0x00ab), unichr(0x00bb), unichr(0x2039), unichr(0x203a),
        unichr(0x2018), unichr(0x2019), unichr(0x201a), unichr(0x201b),
        unichr(0x201c), unichr(0x201d), unichr(0x201e), unichr(0x201f),
        u'<', u'>', u'<<', u'>>',
    ])
QuoteCharacters = _to_unicode(QuoteCharacters)

try:
    DashCharacters
except NameError:
    DashCharacters = u' '.join([unichr(0x2014), unichr(0x2015), unichr(0x2013)])
DashCharacters = _to_unicode(DashCharacters)

try:
    MaxExamples
except NameError:
    MaxExamples = u'25'
MaxExamples = _to_unicode(MaxExamples)
try:
    _max_examples = int(MaxExamples)
except (TypeError, ValueError):
    _max_examples = 25
_max_examples = max(1, min(_max_examples, 500))

try:
    Project
except NameError:
    Project = u''
Project = _to_unicode(Project)

# ---------------------------------------------------------------------------
# Book names (Paratext's book order, 1-123) -- same list used elsewhere
# in this repo (project_BT_reference_tool.py / convert_codes.py).
# ---------------------------------------------------------------------------

BOOK_NAMES = [None] + (
    u'GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO '
    u'ECC SNG ISA JER LAM EZK DAN HOS JOL AMO OBA JON MIC NAM HAB ZEP HAG ZEC MAL MAT '
    u'MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI 2TI TIT PHM HEB JAS 1PE '
    u'2PE 1JN 2JN 3JN JUD REV TOB JDT ESG WIS SIR BAR LJE S3Y SUS BEL 1MA 2MA 3MA 4MA '
    u'1ES 2ES MAN PS2 ODA PSS JSA JDB TBS SST DNT BLT XXA XXB XXC XXD XXE XXF XXG FRT '
    u'BAK OTH 3ES EZA 5EZ 6EZ INT CNC GLO TDX NDX DAG PS3 2BA LBA JUB ENO 1MQ 2MQ 3MQ '
    u'REP 4BA LAO').split()


def _book_label(book_num):
    if book_num is not None and 1 <= book_num < len(BOOK_NAMES) and BOOK_NAMES[book_num]:
        return BOOK_NAMES[book_num]
    return u'Book {0}'.format(book_num) if book_num is not None else u'?'


def _he(s):
    return s.replace(u'&', u'&amp;').replace(u'<', u'&lt;').replace(u'>', u'&gt;')


# ---------------------------------------------------------------------------
# Regex patterns
# ---------------------------------------------------------------------------

# Blank out footnotes/cross-refs with equal-length spaces so offsets survive.
INLINE_RE = re.compile(ur'\\f\s.*?\\f\*|\\x\s.*?\\x\*|\\fig\s.*?\\fig\*', re.UNICODE | re.DOTALL)


# The attributes of a character marker (USFM 3), from "|" to the closing
# marker: \w gente|strong="G02532"\w* -- their straight quotes are not
# quotation marks (PDT15 MAT 22:33 was reported as two unclosed quotes).
ATTRIBUTE_RE = re.compile(ur'\|[^\\|\r\n]*(?=\\\+?[a-zA-Z][a-zA-Z0-9]*\*)', re.UNICODE)


def _blank_inline(text):
    text = INLINE_RE.sub(lambda m: u' ' * len(m.group(0)), text)
    return ATTRIBUTE_RE.sub(lambda m: u' ' * len(m.group(0)), text)


CHAPTER_RE = re.compile(ur'\\c\s+(\d+)', re.UNICODE)
VERSE_RE = re.compile(ur'\\v\s+(\d+(?:[,-]\d+)*)\s*', re.UNICODE)
USFM_MARKER_RE = re.compile(ur'\\[a-zA-Z][a-zA-Z0-9]*\*?', re.UNICODE)

# True paragraph/poetry/list body-text markers only -- excludes section
# headings (s#), descriptive titles (d), and speaker labels (sp), which are
# not paragraph text and should not trigger continuer or dash-quote logic.
PARAGRAPH_MARKER_RE = re.compile(
    ur'\\(?:cls|pmo|pmc|pmr|pm|po|pr|pc|ph\d*|pi\d*|mi|nb|m|p|b'
    ur'|qac|qm\d*|qr|qc|qs|qa|qd|q\d*'
    ur'|lim\d*|litl|li\d*|lh|lf)\b',
    re.UNICODE)

# The "\m" margin paragraph specifically -- USFM's marker for continuing the
# SAME paragraph without a new first-line indent, as opposed to "\p" which
# conventionally starts a genuinely new paragraph/speaker turn. A dash sitting
# right after "\m" needs to be told apart from a dash after "\p"/"\q#" -- see
# the dash-handling branch in checkChapter.
MARGIN_MARKER_RE = re.compile(ur'\\m\b', re.UNICODE)

# Poetry markers specifically (the same set folded into PARAGRAPH_MARKER_RE
# above) -- a poetry sub-line break is a typographic device for laying out
# embedded verse (e.g. an OT citation quoted inline within NT prose dialogue),
# not a new paragraph/speaker turn. Used in checkChapter to stop these
# sub-line breaks from implicitly ending a still-open dash-quotation, whose
# speech may legitimately span several \q# lines before its real closer.
POETRY_MARKER_RE = re.compile(ur'\\(?:qac|qm\d*|qr|qc|qs|qa|qd|q\d*)\b', re.UNICODE)

# Headings and labels between paragraphs. A
# quotation goes on across them (PDT15 MAT 19:28 - 20:1: a speech goes on
# after "\c 20" and "\s1 ..." with the continuer at 20:1), so they neither
# end a dash quotation nor need a continuer.
HEADING_MARKER_RE = re.compile(
    ur'\\(?:ms\d*|mr|mte\d*|mt\d*|s\d*|sr|r|d|sp|cl|cd)\b', re.UNICODE)

# Prose paragraphs and list items: where a project that uses continuers
# repeats them for every quotation still open. A paragraph like this that
# does not start with those continuers means the quotations were meant to be
# closed before it; see _close_unfinished. Not "\m"/"\mi"/"\nb" (the same
# paragraph going on) and not poetry lines.
PROSE_PARAGRAPH_RE = re.compile(
    ur'\\(pmo|pmc|pmr|pm|po|pr|pc|ph\d*|pi\d*|p|lim\d*|li\d*)\b', re.UNICODE)


def _expects_continuer(name, singles):
    # "pi" in ContinueAt also covers "\pi1", and "pi1" covers "\pi".
    return (name in singles or
            (name.endswith(u'1') and name[:-1] in singles) or
            (name + u'1') in singles)


def _skip_markers_and_space(text, pos):
    n = len(text)
    while pos < n:
        c = text[pos]
        if c in u' \t\r\n':
            pos += 1
            continue
        if c in u'[]':
            # Editorial bracket notation (USFM's convention for textually-
            # disputed passages, e.g. Mark 16:9-20) commonly sits right at
            # the start of a paragraph, before the real quote-relevant
            # content -- skip past it so paragraph-start detection lands on
            # the actual character instead of stopping on the bracket.
            pos += 1
            continue
        vm = VERSE_RE.match(text, pos)
        if vm:
            pos = vm.end()
            continue
        mm = USFM_MARKER_RE.match(text, pos)
        if mm:
            pos = mm.end()
            continue
        break
    return pos


def _is_word_char(c):
    if c is None:
        return False
    cat = unicodedata.category(c)
    return cat[0] == u'L' or cat in (u'Mn', u'Mc', u'Me')


def _is_digit(c):
    # A number beside a quotation mark: an opening quote followed by "100"
    # opens (PDT15 LUK 16:6, "100 barriles ... de aceite" in curly quotes, was
    # not opened, so its closing quote closed the quotation of 16:1 instead).
    # A letter on the other side wins: the number before a mark is often a
    # verse number ("\v 4 " then a quote), and "<t> 30" is a tab placeholder.
    return c is not None and unicodedata.category(c) == u'Nd'


_ANGLE_OPEN = u'<<'
_ANGLE_CLOSE = u'>>'


def _char_role(token):
    # << / >> are fixed two-character tokens (unicodedata.category only
    # accepts single characters), so special-case them before category
    # lookup.
    if token == _ANGLE_OPEN:
        return u'open'
    if token == _ANGLE_CLOSE:
        return u'close'
    cat = unicodedata.category(token)
    if cat in (u'Pi', u'Ps'):
        return u'open'
    if cat == u'Pf':
        return u'close'
    return u'ambiguous'


def _skip_markers_and_space_reverse(text, pos):
    """Mirror of _skip_markers_and_space, walking backward from `pos`:
    skips whitespace, `[`/`]`, and any USFM marker (\\tag or \\tag*) whose
    match ends exactly at the current position. Needed so opener/closer
    adjacency checks aren't fooled by an inline character-style marker
    (e.g. \\tl, \\tl*, \\wj) sitting directly between a quote mark and its
    neighboring word -- the same class of problem the forward version
    already solves for `[`/`]` (see the MAT 23:2 bracket-notation fix)."""
    while pos > 0:
        c = text[pos - 1]
        if c in u' \t\r\n' or c in u'[]':
            pos -= 1
            continue
        bs = text.rfind(u'\\', max(0, pos - 20), pos)
        if bs != -1:
            mm = USFM_MARKER_RE.match(text, bs)
            if mm and mm.end() == pos:
                pos = bs
                continue
        break
    return pos


def _prev_nonspace(text, pos):
    j = _skip_markers_and_space_reverse(text, pos)
    return text[j - 1] if j > 0 else None


def _next_nonspace_from(text, pos):
    """First non-space, non-marker character at or after `pos` (pos is
    typically a matched token's end offset, so this looks at what
    immediately follows the token, unlike _prev_nonspace which looks
    before a start offset). Delegates to _skip_markers_and_space so an
    inline character-style marker sitting right against the token (e.g.
    an opening curly quote immediately before "\\tl Text") doesn't hide
    the real next word from view."""
    j = _skip_markers_and_space(text, pos)
    return text[j] if j < len(text) else None


def _verse_positions(text):
    return [(m.end(), m.group(1)) for m in VERSE_RE.finditer(text)]


def _verse_at(positions, offset):
    label = None
    for start, v in positions:
        if start <= offset:
            label = v
        else:
            break
    return label if label is not None else u'-'


def _paragraph_start_positions(text):
    positions = set()
    for m in PARAGRAPH_MARKER_RE.finditer(text):
        positions.add(_skip_markers_and_space(text, m.end()))
    # Additional marker types this specific project's own Settings.xml
    # (ContinueAt) declares as valid continuation points -- e.g. a section
    # heading (\s) -- which the generic hardcoded set above deliberately
    # excludes for projects that don't use them that way.
    if _EXTRA_CONTINUER_MARKER_RE:
        for m in _EXTRA_CONTINUER_MARKER_RE.finditer(text):
            positions.add(_skip_markers_and_space(text, m.end()))
    return positions


_STRAY_BACKSLASH_RE = re.compile(ur'\\(?![a-zA-Z])', re.UNICODE)


def _snippet(text, i, token_end, c):
    start = max(0, i - 25)
    end = min(len(text), token_end + 25)
    s = text[start:i] + u'[' + c + u']' + text[token_end:end]
    s = s.replace(u'\r', u'').replace(u'\n', u' ')
    s = USFM_MARKER_RE.sub(u'', s)
    # A marker may be truncated by the snippet window edge, leaving a lone
    # backslash with no following letter -- drop it rather than show a stray "\".
    s = _STRAY_BACKSLASH_RE.sub(u'', s)
    return u' '.join(s.split())


# ---------------------------------------------------------------------------
# Project Settings.xml -- comparison-only, never authoritative. See plan:
# actual usage is always discovered independently from the scanned text.
# ---------------------------------------------------------------------------

def _project_directory():
    scr = getattr(checking, 'scr', None)
    if scr is None:
        return None
    d = getattr(scr, 'Directory', None)
    if not d:
        return None
    if isinstance(d, bytes):
        d = d.decode('mbcs')
    return d


def _read_configured_levels(directory):
    if not directory:
        return []
    settings_path = os.path.join(directory, u'Settings.xml')
    if not os.path.isfile(settings_path):
        return []
    open_path = settings_path.encode('mbcs') if isinstance(settings_path, type(u'')) else settings_path
    try:
        with open(open_path, 'rb') as f:
            data = f.read()
        root = ET.fromstring(data)
    except Exception:
        return []

    def _text(tag):
        el = root.find(tag)
        if el is None or el.text is None:
            return None
        return _to_unicode(el.text)

    levels = []
    pairs = [
        (u'Quotes', u'Continuer', u'ContinueQuotes'),
        (u'InnerQuotes', u'InnerContinuer', u'ContinueInnerQuotes'),
        (u'InnerInnerQuotes', u'InnerInnerContinuer', u'ContinueInnerInnerQuotes'),
    ]
    for idx, (quote_tag, cont_tag, enable_tag) in enumerate(pairs, start=1):
        qtext = _text(quote_tag)
        if not qtext or not qtext.strip():
            continue
        parts = qtext.split()
        open_c = parts[0] if len(parts) > 0 else u''
        close_c = parts[1] if len(parts) > 1 else u''
        continuer = _text(cont_tag) or u''
        enabled = (_text(enable_tag) or u'').strip().lower() == u'yes'
        # Settings.xml can declare more than one valid opener for a level
        # using "|" (e.g. YUI/ZTG: an opening curly quote, "|", an em
        # dash, then a closing curly quote -- a dash is an
        # equally valid alternate opener to the curly quote, sharing the
        # SAME closer/continuer). Record any alternate that is itself a
        # dash character so a dash-dialogue open can later be recognized
        # as belonging to this level for continuer purposes -- referenced
        # here via the module-global `_dash_chars`, defined further down in
        # the file but already populated by the time this function is
        # actually called (after `checking.setupCheck()`).
        dash_alt = None
        for alt in open_c.split(u'|'):
            if alt in _dash_chars:
                dash_alt = alt
                break
        levels.append({
            'level': idx, 'open': open_c, 'close': close_c,
            'continuer': continuer, 'continue_enabled': enabled,
            'dash_opener': dash_alt,
            # The "|" alternatives one by one (bmuSomsi: level 1 opens with
            # either curly double or curly single, and its continuer is
            # "double|single"). Compare characters with these lists, never
            # with the raw strings above, which are kept for display only.
            'opens': _alternatives(open_c), 'closes': _alternatives(close_c),
            'continuers': _alternatives(continuer),
        })
    return levels


def _alternatives(s):
    return [p for p in (s or u'').split(u'|') if p]


def _continuers_for(cfg, opener):
    """The continuers allowed for a quotation of this configured level that
    was opened with `opener`. When the level lists as many continuers as
    openers, they pair up by position (bmuSomsi: an opening curly double
    continues with a curly double, an opening curly single with a curly
    single); otherwise any listed continuer is accepted."""
    conts = cfg['continuers']
    opens = cfg['opens']
    if opener in opens and len(conts) == len(opens) and len(conts) > 1:
        return [conts[opens.index(opener)]]
    return conts


def _read_continue_at(directory):
    """Reads Settings.xml's ContinueAt (e.g. "p pi b/q1 c/q1 s/q1 s/p"), a
    per-project list of marker names/transitions where this project expects a
    quotation continuer to appear. Returns a frozenset of bare marker names
    (e.g. {'p','pi','b','q1','c','s'}). Different projects genuinely use
    different marker sets for this (PDT15-style projects never continue at a
    section heading; DBTALP-style ones do, and also continue across a new
    chapter) -- a single hardcoded marker list can't cover every convention,
    so this is read as ADDITIONAL positions on top of the generic hardcoded
    set (see PARAGRAPH_MARKER_RE), never a replacement, to avoid regressing
    projects that don't set it. Absent/empty -> empty frozenset, no effect."""
    if not directory:
        return frozenset()
    settings_path = os.path.join(directory, u'Settings.xml')
    if not os.path.isfile(settings_path):
        return frozenset()
    open_path = settings_path.encode('mbcs') if isinstance(settings_path, type(u'')) else settings_path
    try:
        with open(open_path, 'rb') as f:
            data = f.read()
        root = ET.fromstring(data)
    except Exception:
        return frozenset()
    el = root.find(u'ContinueAt')
    if el is None or not el.text:
        return frozenset()
    text = _to_unicode(el.text)
    markers = set()
    for chunk in text.split():
        for part in chunk.split(u'/'):
            part = part.strip()
            if part:
                markers.add(part)
    return frozenset(markers)


def _continue_at_singles(directory):
    """The ContinueAt entries that are a single marker ("p", "pi", "li"),
    not a transition ("b/q1"): the paragraph markers where this project
    expects every open quotation to show its continuer. Without a
    ContinueAt setting, only "\\p". Used by _close_unfinished, together with
    PROSE_PARAGRAPH_RE, so a list (PDT15: \\li1 lines inside a quotation,
    with no continuers) never ends a quotation unless the project says so."""
    text = None
    if directory:
        settings_path = os.path.join(directory, u'Settings.xml')
        open_path = settings_path.encode('mbcs') if isinstance(settings_path, type(u'')) else settings_path
        try:
            with open(open_path, 'rb') as f:
                el = ET.fromstring(f.read()).find(u'ContinueAt')
            if el is not None and el.text:
                text = _to_unicode(el.text)
        except Exception:
            text = None
    if not text:
        return frozenset([u'p'])
    return frozenset(chunk for chunk in text.split() if u'/' not in chunk)


def _continue_at_transitions(directory):
    """The ContinueAt entries that are a transition, "before/after" (PDT15:
    "b/q1", "p/q1", "s/q1", "c/q1", "b/li"): a paragraph of the second kind
    right after one of the first kind is a place where every open quotation
    shows its continuer, even a poetry line. Returns a list of (before,
    after) pairs; empty without ContinueAt."""
    pairs = []
    for chunk in _read_continue_at_text(directory).split():
        parts = chunk.split(u'/')
        if len(parts) == 2 and parts[0] and parts[1]:
            pairs.append((parts[0], parts[1]))
    return pairs


def _read_continue_at_text(directory):
    if not directory:
        return u''
    settings_path = os.path.join(directory, u'Settings.xml')
    open_path = settings_path.encode('mbcs') if isinstance(settings_path, type(u'')) else settings_path
    try:
        with open(open_path, 'rb') as f:
            el = ET.fromstring(f.read()).find(u'ContinueAt')
        if el is not None and el.text:
            return _to_unicode(el.text)
    except Exception:
        pass
    return u''


# ---------------------------------------------------------------------------
# Character sets and combined scan regex
# ---------------------------------------------------------------------------

# Options list characters space-separated (e.g. guillemets/curly quotes)
# so individual characters are easy to tell apart; split on whitespace
# rather than treating the whole option string as a set of characters.
# --- Mexico rule: team rules as options (added by make_mexico_quotes.py) -----
# Paratext keeps these option values in the project's Settings.xml under the
# option's name, hence the "Mx" names (a plain "Continuer" would be
# Paratext's own quotation setting). Empty = Settings.xml, as before.
try:
    MxLevel1Openers
except NameError:
    MxLevel1Openers = u''
try:
    MxMarksAfterDashOrPoetry
except NameError:
    MxMarksAfterDashOrPoetry = u''
try:
    MxContinuer
except NameError:
    MxContinuer = u''


def _mx_marks(v):
    v = _to_unicode(v).strip()
    if v.lower() == u'nullvalue':
        return []
    return v.split()


_mx_l1_openers = _mx_marks(MxLevel1Openers)
_mx_after = _mx_marks(MxMarksAfterDashOrPoetry)[:2]
_mx_cont = (_mx_marks(MxContinuer) or [None])[0]
_mx_opt_dashes = [x for x in _mx_l1_openers if x in DashCharacters.split() or
                  (len(x) == 1 and unicodedata.category(x) == 'Pd')]
_mx_options_on = bool(_mx_l1_openers or _mx_after or _mx_cont)
# The marks the options name are scanned even when the character options
# leave them out.
DashCharacters = u' '.join(DashCharacters.split() +
                           [x for x in _mx_opt_dashes if x not in DashCharacters.split()])
_mx_extra = [x for x in _mx_l1_openers + _mx_after + ([_mx_cont] if _mx_cont else [])
             if x not in _mx_opt_dashes and x not in QuoteCharacters.split()]
QuoteCharacters = u' '.join(QuoteCharacters.split() + _mx_extra)
# --- end of the team rules options -------------------------------------------

_quote_chars = frozenset(QuoteCharacters.split())
_dash_chars = frozenset(DashCharacters.split())
_all_chars = _quote_chars | _dash_chars

# Punctuation that commonly follows an opening quote before the first word
# (e.g. Spanish inverted question/exclamation marks, U+00BF/U+00A1, inside
# guillemets). Built with unichr() rather than literal non-ASCII characters
# -- see feedback_cms_py_source_ascii_only in project memory.
_OPENER_FOLLOW_PUNCT = frozenset(unichr(0x00bf) + unichr(0x00a1))

# << and >> are always treated as quotation marks (an ASCII approximation of
# guillemets some projects key in when proper Unicode input isn't available),
# in addition to whatever single characters QuoteCharacters/DashCharacters
# list -- checked first in the alternation since they are two characters wide.
_alt_parts = [re.escape(_ANGLE_OPEN), re.escape(_ANGLE_CLOSE)]
if _all_chars:
    _alt_parts.append(u'[' + re.escape(u''.join(_all_chars)) + u']')
CHAR_RE = re.compile(u'|'.join(_alt_parts), re.UNICODE)

# ---------------------------------------------------------------------------
# Collected data (module-level, accumulated across the whole project scan)
# ---------------------------------------------------------------------------

_stats = {}      # char -> {bucket: count}
_examples = {}   # (char, bucket) -> [(ref, snippet), ...] capped at _max_examples
_level_usage = {}  # level(int) -> {(open_char, close_char): count}
_unclosed = []   # [{'book':, 'char':, 'level':, 'opened_ref':}, ...]
# HTML-report-only, unlike the buckets recorded via _record: an open quote is
# only known to be unclosed once the book changes or the whole scan ends (see
# _flush_unclosed), by which point the chapter `text` its opening position
# belongs to is no longer the one checkChapter is currently processing -- so
# there is no valid offset left to report it through checking.outputError.

# A dash-opened quotation conventionally has no matching closing dash -- it is
# considered finished at the end of the paragraph it opened in (or sooner, if
# an explicit closing dash is found first; see _finish_open_dash / the dash
# branch in checkChapter). This label marks that implicit, no-error closure
# in the level-usage table, distinct from a real character pair.
_DASH_NO_CLOSER = u'(no closing dash)'

_state = {'stack': [], 'prev_book': None, 'dash_open': None, 'dropped': []}

# --- Mexico rule (added by CMS\tools\make_mexico_quotes.py) ----------------
# Some teams take the text of poetry lines (\q, \q1..., \qm...) as a level-1
# quotation, so a quotation that starts in a poetry line with nothing else
# open uses the level-2 marks (ZPVRV PSA 2:6-7: a "\q1" line starting with a
# curly double quote, level 2 of "<<|-- >>"). They do so only sometimes, so
# each such quotation is judged by its first mark: a level-2 opener that is
# not also a level-1 opener puts a hidden level-1 entry ('implicit') under it
# on the stack, so it is level 2 and what it holds level 3; a level-1 opener
# is the usual way. The hidden entry is never reported, needs no continuer and
# is never closed by a mark; it is dropped once nothing is left above it.
# Both ways are counted, and the ones that follow the less-used way are
# reported at the end (_mx_report_minority), when the majority is known.
_mx = {'raw': None, 'text': u'', 'book': None, 'chapter': 0, 'poetry': ([], [], [], [], []),
       'mexico': [], 'usual': [], 'flagged': [], 'l2': {}, 'bad': [],
       'settings_cont': [], 'wrong_cont': {}, 'ref_at': None, 'carry': False}
_MX_POETRY_NAME_RE = re.compile(ur'^(?:q\d*|qm\d*)$', re.UNICODE)
# Character styles that PARAGRAPH_MARKER_RE also matches ("\qs Selah\qs*"):
# they do not end the poetry line they sit in.
_MX_INLINE_NAMES = frozenset([u'qs', u'qac'])
# Blank lines and paragraphs that go on with the paragraph before ("\\m"),
# passed over when looking for the paragraph a poetry block follows.
_MX_GOES_ON = frozenset([u'b', u'm', u'mi', u'nb'])


def _mx_poetry_marks(text, cm):
    """The chapter's paragraph, heading and chapter markers: (starts, is
    poetry line, name, end, is heading)."""
    starts, flags, names, ends, heads = [], [], [], [], []
    for start, name, end, is_heading in _paragraph_marks(text, cm):
        if name in _MX_INLINE_NAMES:
            continue
        starts.append(start)
        flags.append((not is_heading) and bool(_MX_POETRY_NAME_RE.match(name)))
        names.append(name)
        ends.append(end)
        heads.append(is_heading)
    return (starts, flags, names, ends, heads)


def _mx_in_poetry(i):
    starts, flags = _mx['poetry'][0], _mx['poetry'][1]
    k = bisect.bisect_right(starts, i) - 1
    return k >= 0 and flags[k]


def _mx_after_dash_speech(i):
    """True when the poetry line holding `i` follows, past only blank lines
    other poetry lines and "\\m" lines, a paragraph that starts with a dialogue dash.
    Such poetry is mostly a citation inside that speech (PDT15 MAT 21:16:
    "\\p --Si, los oigo. ...?", "\\b", then "\\q1" lines quoting Psalm 8 with
    a curly double quote, level 2 inside the speech), even where the dash
    quotation was ended at the "\\b" (ContinueAt "b/q1"). Not counted."""
    starts, flags, names, ends, heads = _mx['poetry']
    text = _mx['text']
    k = bisect.bisect_right(starts, i) - 1
    while k >= 0 and (flags[k] or names[k] in _MX_GOES_ON):
        k -= 1
    if k < 0 or heads[k]:
        return False
    j = _skip_markers_and_space(text, ends[k])
    return j < len(text) and text[j] in _dash_chars


def _mx_levels():
    """(level-1 openers, level-2 openers) from Settings.xml, or None."""
    cfg1 = _configured_by_level.get(1)
    cfg2 = _configured_by_level.get(2)
    if not cfg1 or not cfg2 or not cfg1['opens'] or not cfg2['opens']:
        return None
    return (cfg1['opens'], cfg2['opens'])


def _mx_poetry_open(i, end, c, ref, snippet):
    """Called for every opening mark, before it is put on the stack."""
    if _state['stack'] or _state['dash_open'] or not _mx_in_poetry(i):
        return
    if _mx_after_dash_speech(i):
        return
    item = (_mx['book'], _mx['chapter'], _mx['raw'], i, end, ref, snippet)
    if _mx_after:
        # Team rules: poetry is level 1, and its level 2 opens with the
        # option's mark. Only a mark that opens level 1 and not that one is
        # the usual way; anything else is level 2 (and checked in
        # _mx_after_push).
        cfg1 = _configured_by_level.get(1)
        if c in (cfg1['opens'] if cfg1 else []) and c != _mx_after[0]:
            _mx['usual'].append(item)
            return
        _state['stack'].append({'char': u'', 'level': 1, 'ref': ref, 'implicit': True})
        _mx['mexico'].append(item)
        return
    levels = _mx_levels()
    if not levels:
        return
    l1, l2 = levels
    if c in l2 and c not in l1:
        _state['stack'].append({'char': u'', 'level': 1, 'ref': ref, 'implicit': True})
        _mx['mexico'].append(item)
    elif c in l1:
        _mx['usual'].append(item)


def _mx_report_minority():
    """Reports the poetry quotations that follow the less-used way through
    checking.outputError2, the call checking.outputError makes, with
    checking.first set to their book and chapter (the scan is over, so the
    chapter text is the one kept with each)."""
    mexico, usual = _mx['mexico'], _mx['usual']
    if not mexico or not usual or len(mexico) == len(usual):
        return
    if len(mexico) > len(usual):
        items, msg = usual, u'Poetry quotation starts at level 1; most here start at level 2 (Mexico rule)'
    else:
        items, msg = mexico, u'Poetry quotation starts at level 2 (Mexico rule); most here start at level 1'
    _mx['flagged'] = items
    first = getattr(checking, 'first', None)
    out2 = getattr(checking, 'outputError2', None)
    if first is not None and out2 is not None:
        for book, chapter, raw, begin, end, _ref, _snip in items:
            try:
                first.Book = book
                first.Chapter = chapter
                out2(raw, begin, end, msg, chapter)
            except Exception:
                pass
    sys.stdout.write(_paratext_list_safe(u'# {0} poetry quotation(s) do not follow the way most poetry quotations here are marked\n'.format(len(items))))


def _mx_items_html(items, label, limit, problem):
    shown = items if limit is None else items[:limit]
    rows = u''.join(
        u'<li>{0} &mdash; <code>{1}</code></li>'.format(_ref_link(_he(ref), _goto(ref)), _he(snippet))
        for _b, _c, _r, _i, _e, ref, snippet in shown)
    if len(items) > len(shown):
        rows += u'<li>' + u'+{0} more not shown.'.format(len(items) - len(shown)) + u'</li>'
    summary = u'{0} ({1})'.format(_he(label), len(items))
    if problem:
        summary = _found_html(summary, len(items))
    return u'<details><summary>{0}</summary><ul>{1}</ul></details>'.format(summary, rows)


def _mx_section_html():
    out = [u'<h2>' + u'2b. Quotations in poetry (Mexico rule)' + u'</h2>']
    levels = _mx_levels()
    if _mx_after:
        cfg1 = _configured_by_level.get(1)
        levels = ([x for x in (cfg1['opens'] if cfg1 else []) if x != _mx_after[0]], _mx_after[:1])
    if not levels:
        out.append(u'<p><i>' + u'Settings.xml does not give both level-1 and level-2 quotation marks, so the Mexico rule could not be applied.' + u'</i></p>')
        return out
    l1, l2 = levels
    out.append(u'<p><i>' + _he(u'With the Mexico rule, the text of poetry lines (\\q, \\q1, \\q2..., \\qm...) counts as a level-1 quotation. A quotation that starts in a poetry line with no other quotation open is judged by its first mark: a level-2 mark ({l2}) means the poetry is taken as level 1, so this quotation is level 2 and the quotations inside it are level 3; a level-1 mark ({l1}) means the usual way (level 1). Not counted here: quotations inside a speech that is already open, poetry that follows a paragraph starting with a dialogue dash (taken as part of that speech), and dialogue dashes.').replace(u'{l1}', u' '.join(_fmt_char(x) for x in l1))
               .replace(u'{l2}', u' '.join(_fmt_char(x) for x in l2)) + u'</i></p>')
    if not [x for x in l2 if x not in l1]:
        out.append(u'<p>' + u'Settings.xml gives the same marks to level 1 and level 2, so the two ways cannot be told apart.' + u'</p>')
        return out
    mexico, usual = _mx['mexico'], _mx['usual']
    if not mexico and not usual:
        out.append(u'<p>' + u'No quotation starts in a poetry line with nothing else open.' + u'</p>')
        return out
    books = []
    counts = {}
    for key, items in (('m', mexico), ('u', usual)):
        for item in items:
            if item[0] not in counts:
                books.append(item[0])
                counts[item[0]] = {'m': 0, 'u': 0}
            counts[item[0]][key] += 1
    books.sort()
    minority = None
    if mexico and usual and len(mexico) != len(usual):
        minority = 'u' if len(mexico) > len(usual) else 'm'
    out.append(u'<table><tr><th>{0}</th><th>{1}</th><th>{2}</th></tr>'.format(
        u'Book', u'Level-2 mark (Mexico rule)', u'Level-1 mark (usual way)'))
    for b in books:
        cm_, cu_ = counts[b]['m'], counts[b]['u']
        out.append(u'<tr><td>{0}</td><td{1}>{2}</td><td{3}>{4}</td></tr>'.format(
            _he(_book_label(b)),
            u' class="warn"' if minority == 'm' and cm_ else u'', cm_,
            u' class="warn"' if minority == 'u' and cu_ else u'', cu_))
    out.append(u'<tr><th>{0}</th><th>{1}</th><th>{2}</th></tr></table>'.format(
        u'Total', len(mexico), len(usual)))
    if not usual:
        out.append(u'<p>' + u'All of them follow the Mexico rule.' + u'</p>')
    elif not mexico:
        out.append(u'<p>' + u'All of them follow the usual way.' + u'</p>')
    elif minority == 'u':
        out.append(u'<p><b>' + u'Most of these quotations follow the Mexico rule. The {n} that start with a level-1 mark are listed below and in Paratext\'s results list, so they can be made the same.'.replace(u'{n}', unicode(len(usual))) + u'</b></p>')
    elif minority == 'm':
        out.append(u'<p><b>' + u'Most of these quotations follow the usual way. The {n} that start with a level-2 mark (Mexico rule) are listed below and in Paratext\'s results list, so they can be made the same.'.replace(u'{n}', unicode(len(mexico))) + u'</b></p>')
    else:
        out.append(u'<p><b>' + u'Both ways are used equally often, so none is reported in Paratext\'s results list. Choose one and make the others the same.' + u'</b></p>')
    if mexico:
        out.append(_mx_items_html(mexico, u'Start with a level-2 mark (Mexico rule)',
                                  None if minority == 'm' else _max_examples, minority == 'm'))
    if usual:
        out.append(_mx_items_html(usual, u'Start with a level-1 mark (usual way)',
                                  None if minority == 'u' else _max_examples, minority == 'u'))
    return out


def _mx_apply_options(levels):
    """Settings.xml's levels with the team rules of the options laid over."""
    if not (_mx_l1_openers or _mx_cont):
        return levels
    levels = list(levels)
    by = dict((cfg['level'], cfg) for cfg in levels)
    if _mx_l1_openers:
        cfg = by.get(1)
        if cfg is None:
            cfg = {'level': 1, 'open': u'', 'close': u'', 'continuer': u'',
                   'continue_enabled': False, 'dash_opener': None,
                   'opens': [], 'closes': [], 'continuers': []}
            levels.insert(0, cfg)
        cfg['opens'] = list(_mx_l1_openers)
        cfg['open'] = u'|'.join(_mx_l1_openers)
        if _mx_opt_dashes:
            cfg['dash_opener'] = _mx_opt_dashes[0]
    if _mx_cont:
        if 1 in by:
            _mx['settings_cont'] = [x for x in by[1]['continuers'] if x != _mx_cont]
        for cfg in levels:
            cfg['continuers'] = [_mx_cont]
            cfg['continuer'] = _mx_cont
            cfg['continue_enabled'] = True
    return levels


def _mx_after_push(i, end, c, ref, snippet):
    """A quotation was just opened. When it is level 2, its marks depend on
    the level-1 quotation it is in (team rules, options only): inside a dash
    speech or poetry, MxMarksAfterDashOrPoetry; inside a quotation mark,
    Settings.xml's level 2. Reported at once when the opening mark is
    another; the closing mark it should have is kept for _mx_check_close."""
    if not _mx_options_on:
        return
    stack = _state['stack']
    if len(stack) < 2 or stack[-1]['level'] != 2:
        return
    entry, parent = stack[-1], stack[-2]
    if parent.get('dash') or parent.get('implicit'):
        if not _mx_after:
            return
        kind = u'poetry' if parent.get('implicit') else u'dash'
        opens, closes = _mx_after[:1], _mx_after[1:2]
    else:
        cfg2 = _configured_by_level.get(2)
        if not cfg2 or not cfg2['opens']:
            return
        kind = u'mark'
        opens, closes = cfg2['opens'], cfg2['closes']
    key = (kind, c)
    _mx['l2'][key] = _mx['l2'].get(key, 0) + 1
    # A wrong opening mark is reported once; its closing mark is not checked.
    entry['mx_close'] = closes if c in opens else None
    if c not in opens:
        checking.outputError(i, end, u'Inside a level-1 quotation mark this quotation should use the level-2 marks of Settings.xml' if kind == u'mark' else u'Inside a dash speech or poetry this quotation should open with the mark set in MxMarksAfterDashOrPoetry')
        _mx['bad'].append((u'open', _mx['book'], ref, snippet, c, opens))


def _mx_closes_in_unit(text, pos, c):
    """True when the mark `c` at `pos` (Settings.xml's continuer, which is also
    an opening mark) is closed by its partner before the paragraph ends, or,
    in poetry, before the run of poetry lines ends. Then it opens a new
    quotation rather than continuing one (nlv ACT 2:17: a "\\q" line starting
    with a curly double quote inside Peter's dash speech, closed at 2:21)."""
    close = None
    for cfg in _configured_levels:
        if c in cfg['opens']:
            k = cfg['opens'].index(c)
            if k < len(cfg['closes']):
                close = cfg['closes'][k]
            break
    if not close or close == c:
        return False
    starts, flags, names = _mx['poetry'][0], _mx['poetry'][1], _mx['poetry'][2]
    k = bisect.bisect_right(starts, pos) - 1
    j = k + 1
    if k >= 0 and flags[k]:
        while j < len(starts) and (flags[j] or names[j] == u'b'):
            j += 1
    stop = starts[j] if j < len(starts) else len(text)
    depth = 1
    for ch in text[pos + 1:stop]:
        if ch == c:
            depth += 1
        elif ch == close:
            depth -= 1
            if depth == 0:
                return True
    return False


def _mx_continuer_marks():
    """The continuers a run of continued paragraphs shows: MxContinuer, or
    level 1's continuers from Settings.xml when it is empty."""
    if _mx_cont:
        return [_mx_cont]
    cfg1 = _configured_by_level.get(1)
    return list(cfg1['continuers']) if cfg1 and cfg1.get('continuers') else []


def _mx_goes_on_before(k, marks):
    """Looks back from paragraph k-1 (past headings, "\\b", "\\c" and empty
    paragraph markers, and past "\\m" paragraphs, which go on with the one
    before): True when that paragraph is a poetry line or starts
    with one of `marks`, False when it is another paragraph, None when the
    chapter has none before k."""
    starts, flags, names, ends, heads = _mx['poetry']
    text = _mx['text']
    j = k - 1
    while j >= 0:
        stop = starts[j + 1] if j + 1 < len(starts) else len(text)
        first = _skip_markers_and_space(text, ends[j])
        if heads[j] or names[j] == u'b' or names[j] == u'c' or first >= stop:
            j -= 1
            continue
        if flags[j] or any(text[first:first + len(x)] == x for x in marks):
            return True
        if names[j] in (u'm', u'mi', u'nb'):
            # Goes on with the paragraph before it (nlvplay MRK 13:26 "\\m"
            # after the poetry of 13:24-25, then 13:28 "\\p" with the continuer).
            j -= 1
            continue
        return False
    return None


def _mx_chapter_carry(book_num, chapter):
    """Called before the next chapter replaces the current one: True when
    the next chapter of the same book follows a paragraph that goes on
    (poetry, or starting with the continuer), so its first continued
    paragraph is not a new run (nlvplay MAT 6:1 after MAT 5:43)."""
    if _mx['book'] != book_num or not _mx['chapter'] or chapter != _mx['chapter'] + 1:
        return False
    return bool(_mx_goes_on_before(len(_mx['poetry'][0]), _mx_continuer_marks()))


def _mx_continuer_kind(i, c):
    """How a continuer with nothing open is labelled. A speech may start
    without a mark, in poetry (nlv MAT 5:3, the Beatitudes as "\\q" lines
    after "kinmilliaya:"), and its later prose paragraphs show the continuer
    (MAT 5:13, 5:14 ...). Poetry is level 1 by the Mexico rule, so that mark
    is reported only at the first paragraph of such a run: one whose
    previous paragraph (past headings, "\\b" and empty paragraph markers,
    into the previous chapter) is a poetry line or itself starts with the
    continuer is accepted. The marks are MxContinuer, or Settings.xml's
    level-1 continuers when it is empty (nlvplay)."""
    marks = _mx_continuer_marks()
    if c not in marks:
        return 'continuer_suspicious'
    k = bisect.bisect_right(_mx['poetry'][0], i) - 1
    found = _mx_goes_on_before(k, marks)
    if found or (found is None and _mx['carry']):
        return 'continuer_reasonable'
    return 'continuer_suspicious'


def _mx_wrong_continuer(text, start, end, c, live):
    """A paragraph goes on with the open quotations but starts with
    Settings.xml's continuer instead of MxContinuer's (nlv EXO 13:5: a dash
    speech going on with a curly double quote), or with another closing-type
    mark (nlv PSA 89:30, JOS 1:7: a right guillemet or a closing double quote). Taken as a continuer, so the
    quotation does not cascade into "not closed" reports, and reported once."""
    # The text then closes that quotation as Settings.xml says (nlv GEN
    # 31:13: the speech ends with a closing curly double quote).
    cfg1 = _configured_by_level.get(1)
    if live and cfg1 and c in _mx['settings_cont']:
        live[0]['mx_closers'] = cfg1['closes']
    key = (_mx['book'], _mx['chapter'], start)
    if key in _mx['wrong_cont']:
        return
    ref = _mx['ref_at'](start) if _mx['ref_at'] else u''
    snippet = _snippet(text, start, end, c)
    _mx['wrong_cont'][key] = True
    checking.outputError(start, end, u'Paragraph continues the quotation with a mark other than the one set in MxContinuer')
    _mx['bad'].append((u'cont', _mx['book'], ref, snippet, c, [_mx_cont]))


def _mx_check_close(i, end, c, opened, ref, snippet):
    exp = opened.get('mx_close')
    if exp and c not in exp:
        checking.outputError(i, end, u'Closing mark does not match the marks this quotation should use')
        _mx['bad'].append((u'close', _mx['book'], ref, snippet, c, exp))


def _mx_rules_html():
    if not _mx_options_on:
        return []
    marks = lambda xs: u' '.join(_fmt_char(x) for x in xs)
    out = [u'<h2>' + u'2c. Team quotation rules (options of this check)' + u'</h2>', u'<p><i>' + _he(u'These rules come from this check\'s options and are used instead of Settings.xml where they differ. Level-1 openers that are dashes have no closing mark: such a speech ends with its paragraph unless the next paragraph starts with the continuer. Each quotation directly inside a level-1 quotation is checked against the marks its level-1 quotation calls for.') + u'</i></p>', u'<ul>']
    cfg1 = _configured_by_level.get(1)
    cfg2 = _configured_by_level.get(2)
    if cfg1 and cfg1['opens']:
        out.append(u'<li>' + _he(u'Level 1 opens with:') + u' ' + marks(cfg1['opens']) + u'</li>')
    if _mx_after:
        out.append(u'<li>' + _he(u'Inside a dash speech or poetry, level 2 uses:') + u' ' + marks(_mx_after) + u'</li>')
    if cfg2 and cfg2['opens']:
        out.append(u'<li>' + _he(u'Inside a level-1 quotation mark, level 2 uses (Settings.xml):') + u' ' + marks(cfg2['opens'] + cfg2['closes']) + u'</li>')
    if cfg1 and cfg1['continuers']:
        out.append(u'<li>' + _he(u'Continuer (one mark for all open quotations):') + u' ' + marks(cfg1['continuers']) + u'</li>')
    out.append(u'</ul>')
    labels = {u'dash': u'Inside a dash speech', u'poetry': u'Inside poetry (level 1)', u'mark': u'Inside a level-1 quotation mark'}
    if _mx['l2']:
        out.append(u'<table><tr><th>{0}</th><th>{1}</th><th>{2}</th><th>{3}</th></tr>'.format(
            u'Level-2 quotation', u'Opens with', u'Count', u'Follows the rules?'))
        for kind in (u'dash', u'poetry', u'mark'):
            for (k, c), n in sorted(_mx['l2'].items(), key=lambda kv: (kv[0][1], -kv[1])):
                if k != kind:
                    continue
                if kind == u'mark':
                    ok = cfg2 is not None and c in cfg2['opens']
                else:
                    ok = bool(_mx_after) and c == _mx_after[0]
                out.append(u'<tr{0}><td>{1}</td><td>{2}</td><td>{3}</td><td>{4}</td></tr>'.format(
                    u'' if ok else u' class="warn"', _he(labels[kind]), _fmt_char(c), n,
                    u'yes' if ok else u'no'))
        out.append(u'</table>')
    if cfg1 and cfg1['continuers']:
        n = sum(_stats.get(x, {}).get('continuer_reasonable', 0) for x in cfg1['continuers'])
        out.append(u'<p>' + _he(u'Paragraphs continuing a quotation with the continuer:') + u' <b>{0}</b></p>'.format(n))
        if _mx['wrong_cont']:
            out.append(u'<p>' + _he(u'Paragraphs continuing a quotation with another mark (Settings.xml\'s continuer, \u00bb, \u201d...):') + u' <b>' +
                       _found_html(unicode(len(_mx['wrong_cont'])), len(_mx['wrong_cont'])) + u'</b></p>')
    bad = _mx['bad']
    if not bad:
        out.append(u'<p>' + _he(u'All level-2 quotations follow these rules.') + u'</p>')
        return out
    out.append(u'<p><b>' + _found_html(u'{0}: {1}'.format(_he(u'Marks that do not follow these rules'), len(bad)), len(bad)) + u'</b></p>')
    books = []
    by_book = {}
    for item in bad:
        if item[1] not in by_book:
            books.append(item[1])
            by_book[item[1]] = []
        by_book[item[1]].append(item)
    for b in books:
        rows = []
        for what, _b, ref, snippet, c, exp in by_book[b]:
            fmt = {u'open': u'opens with {0}; should be {1}', u'close': u'closes with {0}; should be {1}', u'cont': u'continues the quotation with {0}; should be {1}'}[what]
            text = fmt.format(_fmt_char(c), marks(exp))
            rows.append(u'<li>{0} &mdash; <code>{1}</code> &mdash; {2}</li>'.format(
                _ref_link(_he(ref), _goto(ref)), _he(snippet), text))
        out.append(u'<details><summary>{0}</summary><ul>{1}</ul></details>'.format(
            _found_html(u'{0}: {1}'.format(_he(_book_label(b)), len(by_book[b])), len(by_book[b])),
            u''.join(rows)))
    return out
# --- end of the Mexico rule block --------------------------------------------

# Buckets that represent an actual anomaly worth surfacing directly (as
# opposed to opener_reasonable/closer_reasonable/continuer_reasonable/
# dash_dialogue/dash_closing, which are just normal-usage tallies) -- used
# both to highlight these specific columns in the HTML summary table and to
# decide which occurrences get reported live via checking.outputError below.
_WARN_BUCKETS = frozenset([
    u'continuer_suspicious', u'closer_orphan',
    u'midword_possible_apostrophe', u'other_unusual',
])

# Deliberately pure ASCII, with no {0}-style embedded character -- both
# KOG_U and PDT15 (via checking.outputError, in real live Paratext runs)
# crashed on a UnicodeEncodeError as soon as this message contained ANY
# non-ASCII character, mangled (see _paratext_list_safe's docstring) or a
# genuine, unmangled character alike. The actual flagged character is still
# visible to the user via Paratext's own TEXT/snippet column (built by
# checking.py itself from the begin/end offsets into the real source text),
# which is already proven safe -- mid_sentence_capital.py relies on exactly
# that column, always passing an empty message, and never crashes.
_WARN_MESSAGES = {
    u'continuer_suspicious': u'Suspicious continuer at paragraph/poetry-line start with nothing open',
    u'closer_orphan': u'Used as a closer with no matching opener',
    u'midword_possible_apostrophe': u'Used mid-word (possible apostrophe, not a quotation mark)',
    u'other_unusual': u'In an unexpected position',
}


def _paratext_list_safe(s):
    """Historical workaround for a display-only bug in Paratext's results-
    list write pipeline (guillemet-based projects like PDT15 showed a tofu
    glyph instead of the flagged character). NO LONGER used for the message
    passed to checking.outputError() -- see _record() below. Every character
    in the curly-quote/dash block (U+2000-U+206F -- covers all of this
    check's curly quotes and em/en dashes) encodes in UTF-8 as bytes E2 80
    XX, and this transform's utf-8-encode-then-mbcs-decode round trip turns
    that middle 0x80 byte into a literal EURO SIGN (U+20AC) in the
    resulting text -- byte 0x80 is exactly what cp1252 maps it to. That is
    harmless for guillemets (a different, 2-byte UTF-8 encoding that never
    produces a stray euro sign), which is why this looked safe when only
    verified against PDT15. But it means this function unconditionally
    synthesizes a literal euro sign into the message for the (far more
    common) curly-quote/dash convention -- and a real KOG_U crash
    (UnicodeEncodeError, ascii codec, on that exact synthesized euro sign,
    deep in Paratext's own results-list handling, outside anything in this
    file) confirmed that content reaching checking.outputError() is not
    safe. Kept only for the plain-ASCII stdout summary lines below, where
    it is a no-op (pure ASCII text has nothing for the utf-8/mbcs round
    trip to alter) and changing them isn't necessary."""
    return s.encode('utf-8').decode('mbcs', 'replace')


def _record(begin, end, c, bucket, ref, snippet):
    st = _stats.setdefault(c, {})
    st[bucket] = st.get(bucket, 0) + 1
    if bucket in _WARN_BUCKETS:
        # Pure ASCII, no embedded character (see _WARN_MESSAGES above) --
        # any non-ASCII content here crashes checking.outputError()'s
        # downstream handling, confirmed on more than one real project.
        checking.outputError(begin, end, _WARN_MESSAGES[bucket])
    key = (c, bucket)
    lst = _examples.setdefault(key, [])
    if len(lst) < _max_examples:
        lst.append((ref, snippet))


def _finish_open_dash():
    d = _state['dash_open']
    if d:
        pair = (d['char'], _DASH_NO_CLOSER)
        lvl_dict = _level_usage.setdefault(1, {})
        lvl_dict[pair] = lvl_dict.get(pair, 0) + 1
        _state['dash_open'] = None


def _count_dash_end(entry):
    """A dash quotation on the stack ended at the end of its paragraph (no
    closing mark, as Settings.xml has none for that dash)."""
    lvl_dict = _level_usage.setdefault(entry['level'], {})
    pair = (entry['char'], _DASH_NO_CLOSER)
    lvl_dict[pair] = lvl_dict.get(pair, 0) + 1


def _end_dash_quotes(book_num, para_ref):
    """A paragraph ended and the next one does not start with the
    continuers of what is open. A quotation opened with a dash that
    Settings.xml lists as an alternate opener (PDT15: level 1 is "<<|--",
    closing ">>", so the dash has no closing mark) ends at the end of its
    paragraph: it is taken off the stack without a report. Quotations opened
    inside it and still open were not closed in that paragraph: reported."""
    stack = _state['stack']
    k = None
    for idx, entry in enumerate(stack):
        if entry.get('dash'):
            k = idx
            break
    if k is None:
        return
    if len(stack) > k + 1 and not _continuers_expected():
        # Without continuers (ContinueQuotes = No) nothing shows that a
        # quotation goes on in the next paragraph. One still open inside the
        # dash speech means it does (tca2018 LEV 19:2: a dash speech quoting
        # a curly quotation over several paragraphs).
        return
    book_label = _book_label(book_num)
    for entry in stack[k + 1:]:
        if entry.get('dash'):
            _count_dash_end(entry)
        else:
            _unclosed.append({
                'book': book_label, 'char': entry['char'],
                'level': entry['level'], 'opened_ref': entry['ref'],
                'next_para_ref': para_ref,
            })
    _count_dash_end(stack[k])
    _state['stack'] = stack[:k]


def _flush_unclosed(book_num):
    _finish_open_dash()
    if _state['stack']:
        book_label = _book_label(book_num)
        for item in _state['stack']:
            if item.get('implicit'):
                continue
            if item.get('dash'):
                # A dash quotation needs no closing mark.
                _count_dash_end(item)
                continue
            _unclosed.append({
                'book': book_label, 'char': item['char'],
                'level': item['level'], 'opened_ref': item['ref'],
                'next_para_ref': None,
            })
    _state['stack'] = []
    _state['dropped'] = []


def _continuers_expected():
    """True when Settings.xml says this project repeats a continuer at each
    new paragraph of a quotation (ContinueQuotes = Yes, with a continuer)."""
    cfg = _configured_by_level.get(1)
    return bool(cfg and cfg['continue_enabled'] and cfg['continuers'])


def _close_unfinished(book_num, para_ref):
    """A new prose paragraph starts without the continuers of the quotations
    still open. In a project that uses continuers, those quotations should
    have been closed before it: report each one as not closed before the
    paragraph at `para_ref` and start the new paragraph with nothing open.
    Without this, one missing closing mark (or an opening mark typed where
    a closing one belongs) keeps a quotation open to the end of the book,
    and every later continuer then fails to match and opens yet another
    level (bmuSomsi: 1724 "unclosed" quotes, 100+ levels in GEN)."""
    book_label = _book_label(book_num)
    _state['stack'] = [e for e in _state['stack'] if not e.get('implicit')]
    for item in _state['stack']:
        _unclosed.append({
            'book': book_label, 'char': item['char'],
            'level': item['level'], 'opened_ref': item['ref'],
            'next_para_ref': para_ref,
        })
    # Kept through this paragraph: when the next one of these paragraphs
    # starts with their continuers, or a closing mark comes with nothing
    # else open, the quotation simply went on (one paragraph lacked its
    # continuer). It is picked up again then, so that one gap is reported
    # once, here, and its real continuers and closing mark are not reported
    # as well. Forgotten at the next such paragraph otherwise.
    _state['dropped'] = _state['stack']
    _state['stack'] = []


def _log_crash(book_label, chapter_label, exc):
    """Writes full crash diagnostics to our own plain UTF-8 file, entirely
    bypassing checking.py's/Paratext's write pipeline (the same reasoning as
    write_html_report below) -- so a bug in checkChapter can be diagnosed
    even though checking.py's own exception-reporting path has already been
    shown (see the KOG_U crash this guards against) to be unreliable for
    non-ASCII content."""
    directory = _project_directory()
    if not directory:
        return
    try:
        tb_text = _to_unicode(traceback.format_exc())
    except Exception:
        try:
            tb_text = _to_unicode(repr(exc))
        except Exception:
            tb_text = u'<unformattable exception>'
    log_path = os.path.join(directory, u'QuotationExaminerCrash.log')
    open_path = log_path.encode('mbcs') if isinstance(log_path, type(u'')) else log_path
    try:
        with open(open_path, 'ab') as f:
            header = u'--- {0} {1} ---\n'.format(book_label, chapter_label)
            f.write(header.encode('utf-8'))
            f.write(tb_text.encode('utf-8', 'replace'))
            f.write(u'\n'.encode('utf-8'))
    except Exception:
        pass


# ---------------------------------------------------------------------------
checking.setupCheck()

# checking.py's own error handling (in checkAllChapters) can do a plain
# `print`/`sys.stdout.write()` of text that contains a real curly-quote
# character. CPython's `print` statement encodes a unicode value differently
# depending on whether the target is a genuine C-level `file` object (uses a
# hardcoded ascii fallback if no `.encoding` is set -- this is what crashed)
# or a plain Python object with a `.write()` method (forwards the raw
# unicode value, no internal encoding attempt of its own). Simply replacing
# sys.stdout with a non-file wrapper like this one sidesteps that crash,
# regardless of what write() itself does below.
#
# Deliberately NOT pre-encoding every write here: Paratext's own checking.py
# writes (e.g. via outputError2) already handle non-ASCII text correctly on
# their own -- confirmed against a real, working sibling check
# (mid_sentence_capital.py, which doesn't touch encoding at all and whose
# checktext.out output is valid UTF-8 with no BOM). An earlier attempt to
# pre-encode every write here (first to UTF-8, then to the system codepage)
# broke that working behavior instead of fixing anything -- both attempts
# were "confirmed" only against a standalone python.exe test harness, which
# does not share Paratext's embedded interpreter's real default-encoding
# behavior (see project memory / the investigation plan for detail). Pass
# writes straight through; only fall back to a safe replacement if the
# normal write actually raises, so this still never hard-crashes.
class _SafeStdout(object):
    def __init__(self, stream):
        self._stream = stream

    def write(self, s):
        try:
            self._stream.write(s)
        except UnicodeError:
            # The fallback below has itself been observed to raise (see the
            # KOG_U crash it was meant to guard against) -- re-encoding can
            # collide with whatever encoding step Paratext's own write
            # pipeline applies downstream. This write() must never raise, so
            # any failure here is swallowed rather than re-attempted further.
            try:
                if isinstance(s, unicode):
                    self._stream.write(s.encode('utf-8', 'replace'))
                else:
                    self._stream.write(s.decode('utf-8', 'replace').encode('utf-8', 'replace'))
            except Exception:
                pass

    def __getattr__(self, name):
        return getattr(self._stream, name)


sys.stdout = _SafeStdout(sys.stdout)
# ---------------------------------------------------------------------------

_configured_levels = _read_configured_levels(_project_directory())
_configured_levels = _mx_apply_options(_configured_levels)
_configured_by_level = dict((cfg['level'], cfg) for cfg in _configured_levels)

# Dash character -> level, for levels whose Settings.xml opener declares that
# dash as a valid alternate to a curly quote (e.g. YUI: {em-dash: 1}). Empty
# for projects without such a "|" alternation (e.g. PDT15's plain guillemet
# pair), so the dash-continuer recognition added below never engages for them.
_dash_open_levels = dict(
    (cfg['dash_opener'], cfg['level']) for cfg in _configured_levels if cfg.get('dash_opener'))

# With such a dash, a dialogue dash is a real quotation of that level: it
# goes on the quotation stack, so the quotations opened inside it are levels
# 2, 3... (PDT15 GEN 3:3: a curly double quote inside a dash speech is level
# 2, not level 1), a continuer at the next paragraph keeps it open, and it
# ends at the end of its paragraph otherwise (_end_dash_quotes). Projects
# without one keep the dash outside the stack (_state['dash_open']).
for _d in _mx_opt_dashes:
    _dash_open_levels[_d] = 1
_DASH_ON_STACK = bool(_dash_open_levels)


def _effective_configured_for_level(level):
    """Configured-level info to use for `level`, cycling back through the
    configured sequence once `level` exceeds how many levels Settings.xml
    actually defines. Real quotations sometimes nest deeper than a project's
    formally configured levels (e.g. a long multi-layer reported speech) --
    when that happens, translators/typesetters reuse the same 2-3 level
    cycle rather than inventing an unknown convention for a 4th+ level, so
    this assumes the same. Without this, any level beyond what's configured
    falls back to the generic closer-category heuristic, which reintroduces
    the exact swallowed-closer bug this project's continuer/closer mismatch
    exposed -- just one level deeper, where it can no longer self-correct."""
    if not _configured_levels or level is None or level < 1:
        return None
    return _configured_levels[(level - 1) % len(_configured_levels)]


def _dash_closers(cfg, dash):
    """The closing marks of a quotation opened with `dash`. When the level
    lists as many closers as openers they pair up by position (qie_U:
    "<<|-- >>|--" closes the dash with a dash); otherwise the level's
    closers (PDT15 ">>", YUI right curly double) are accepted."""
    if dash in _mx_opt_dashes:
        return []
    opens, closes = cfg['opens'], cfg['closes']
    if dash in opens and len(closes) == len(opens) and len(closes) > 1:
        return [closes[opens.index(dash)]]
    return closes


def _dash_closes(dash_open, c):
    """True when Settings.xml lists the open dash as an opener of a level
    whose closing marks include `c` (see _dash_open_levels)."""
    if dash_open.get('implicit'):
        return False
    if dash_open.get('mx_closers'):
        return c in dash_open['mx_closers']
    level = dash_open.get('level')
    cfg = _effective_configured_for_level(level) if level else None
    return bool(cfg and c in _dash_closers(cfg, dash_open['char']))


def _match_continuer_run(text, start_pos, stack):
    """Tries to match consecutive continuer characters at start_pos against
    ALL of the stack's currently-open levels, OUTER to INNER (stack[0]
    first, matching e.g. DBTALP's opening-curly-double-quote then
    opening-curly-single-quote -- a level-1 continuer, a space,
    then a level-2 continuer, reminding the reader both levels are still
    open across one paragraph break). Whitespace/markers between
    consecutive continuers are skipped. Returns a list of
    (char, char_start, char_end), one per stack level in order, ONLY if
    every level matched -- an all-or-nothing match, not just an outer
    prefix. A character that matches an OUTER level's continuer but is not
    immediately followed by the INNER level's continuer too (e.g. a level-1
    opening curly double-quote opening a fresh level-3 quote while a
    level-2 quote is separately still open, where that same character
    also happens to be level-1's continuer) is genuinely ambiguous from
    the character alone -- requiring the full stack to match is what
    tells a real continuation (every open level reminded together) apart
    from a coincidental character collision (see Hebrews 3:10-11, where an
    opening curly double-quote matches level 1's continuer but is not
    followed by level 2's, and must fall through to open a fresh level 3
    instead of being swallowed as continuing level 1)."""
    matched = []
    pos = start_pos
    if _mx_cont:
        # Team rules: one continuer goes on with every open quotation.
        live = [e for e in stack if not e.get('implicit')]
        m = CHAR_RE.match(text, pos)
        if live and m and m.group() == _mx_cont:
            return [(m.group(), pos, m.end())]
        if (live and m and m.group() in _mx['settings_cont'] and
                not _mx_closes_in_unit(text, pos, m.group())):
            _mx_wrong_continuer(text, pos, m.end(), m.group(), live)
            return [(m.group(), pos, m.end())]
        if (live and m and m.group() != _mx_cont and
                _char_role(m.group()) == u'close'):
            # Any other closing-type mark at a paragraph start (nlv PSA
            # 89:30, a right guillemet): a wrong continuer too.
            _mx_wrong_continuer(text, pos, m.end(), m.group(), live)
            return [(m.group(), pos, m.end())]
        return []
    for entry in [e for e in stack if not e.get('implicit')]:
        cfg = _effective_configured_for_level(entry['level'])
        m = CHAR_RE.match(text, pos)
        if not m:
            return []
        cand = m.group()
        if cfg and cfg['continuers']:
            ok = (cand in _continuers_for(cfg, entry['char']))
        else:
            ok = (_char_role(cand) == u'close')
        if not ok:
            return []
        matched.append((cand, pos, m.end()))
        pos = _skip_markers_and_space(text, m.end())
    return matched


_continue_at_markers = _read_continue_at(_project_directory())
_continue_at_single_markers = _continue_at_singles(_project_directory())
_continue_at_pairs = _continue_at_transitions(_project_directory())


def _paragraph_marks(text, cm):
    """The paragraph, heading and chapter markers of a chapter in order:
    (start, name, end, is_heading)."""
    marks = []
    for m in PARAGRAPH_MARKER_RE.finditer(text):
        marks.append((m.start(), text[m.start() + 1:m.end()], m.end(), False))
    for m in HEADING_MARKER_RE.finditer(text):
        marks.append((m.start(), text[m.start() + 1:m.end()], m.end(), True))
    if cm:
        marks.append((cm.start(), u'c', cm.end(), True))
    marks.sort()
    return marks


def _transition_starts(text, cm):
    """Positions of the paragraphs that ContinueAt names as the second half
    of a transition (see _continue_at_transitions), e.g. a "\\q1" line right
    after "\\b", "\\p" or a heading. Without these, a poetry line never ends
    a dash quotation, and the narrator's poetry after a speech (PDT15 AMO
    6:10-11: a dash speech, then "\\b", then "\\q1 Mira, el SENOR...") was
    taken as part of the speech."""
    marks = _paragraph_marks(text, cm)
    found = set()
    for idx in range(1, len(marks)):
        before = marks[idx - 1][1]
        after = marks[idx][1]
        if marks[idx - 1][3] and not marks[idx][3]:
            # The first paragraph after a heading or the chapter number,
            # even "\m" or a poetry line, is a new paragraph (ZTG LUK
            # 20:8-9: a dash speech, "\s1", then "\m" for the narrator).
            found.add(_skip_markers_and_space(text, marks[idx][2]))
            continue
        for x, y in _continue_at_pairs:
            if (_expects_continuer(before, frozenset([x])) and
                    _expects_continuer(after, frozenset([y]))):
                # Not after a colon: a citation set out as poetry ("...said
                # this:", then the words in "\\q1" lines; PDT15 NUM 6:23-24,
                # ZEC 2:4) goes on with the same sentence.
                if _prev_nonspace(text, marks[idx][0]) != u':':
                    found.add(_skip_markers_and_space(text, marks[idx][2]))
                break
    return found
_continue_at_chapter = u'c' in _continue_at_markers
_continue_at_text_markers = _continue_at_markers - frozenset([u'c'])
if _continue_at_text_markers:
    _EXTRA_CONTINUER_MARKER_RE = re.compile(
        ur'\\(?:' + u'|'.join(re.escape(m) for m in sorted(_continue_at_text_markers)) + ur')\b',
        re.UNICODE)
else:
    _EXTRA_CONTINUER_MARKER_RE = None


def _top_dash_index(stack):
    for idx in range(len(stack) - 1, -1, -1):
        if stack[idx].get('dash'):
            return idx
    return None


def _stack_dash(text, i, end, c, ref, snippet, new_paragraph,
                line_starts, margin_starts, prose_starts, book_num, ref_at):
    """A dash, when Settings.xml lists a dash as an alternate opener (see
    _DASH_ON_STACK). Returns the offset to skip to when it began a run of
    continuers, else 0."""
    next_c = _next_nonspace_from(text, end)
    prev_c = _prev_nonspace(text, i)
    is_dialogue_position = (i in line_starts) or (prev_c == u':')
    if i in margin_starts and (_top_dash_index(_state['stack']) is not None or _state['dash_open']):
        # The attribution after an embedded citation (see the "\m" note in
        # _checkChapter_impl): closes the open dash quotation.
        is_dialogue_position = False
    follows_ok = _is_word_char(next_c) or (next_c is not None and next_c in _OPENER_FOLLOW_PUNCT)

    if new_paragraph and _state['stack']:
        run = _match_continuer_run(text, i, _state['stack'])
        if run:
            for r_char, r_start, r_end in run:
                _record(r_start, r_end, r_char, 'continuer_reasonable',
                        ref_at(r_start), _snippet(text, r_start, r_end, r_char))
            return run[-1][2]

    if is_dialogue_position and follows_ok:
        if new_paragraph:
            # A new paragraph starting with a dialogue dash, not with the
            # continuers of what is open: the dash quotations end, and the
            # others were not closed (see _close_unfinished).
            _end_dash_quotes(book_num, ref)
            if i in prose_starts:
                if _state['stack']:
                    _close_unfinished(book_num, ref)
                else:
                    _state['dropped'] = []
        _finish_open_dash()
        stack = _state['stack']
        if c in _dash_open_levels:
            if stack and stack[-1].get('dash'):
                # A new speaker in the same paragraph ends the last one.
                _count_dash_end(stack.pop())
            stack.append({'char': c, 'level': len(stack) + 1, 'ref': ref, 'dash': True})
        else:
            # A dash Settings.xml does not list: as in projects without one.
            _state['dash_open'] = {'char': c, 'ref': ref, 'level': None}
        _record(i, end, c, 'dash_dialogue', ref, snippet)
        return 0

    stack = _state['stack']
    k = _top_dash_index(stack)
    if k is not None:
        # An explicit closing dash ("--No se --respondio Cain").
        opened = stack.pop(k)
        lvl_dict = _level_usage.setdefault(opened['level'], {})
        pair = (opened['char'], c)
        lvl_dict[pair] = lvl_dict.get(pair, 0) + 1
        _record(i, end, c, 'dash_closing', ref, snippet)
    elif _state['dash_open']:
        opened = _state['dash_open']
        pair = (opened['char'], c)
        lvl_dict = _level_usage.setdefault(1, {})
        lvl_dict[pair] = lvl_dict.get(pair, 0) + 1
        _state['dash_open'] = None
        _record(i, end, c, 'dash_closing', ref, snippet)
    return 0


def _checkChapter_impl(reference, text, lastChapter):
    book_num = reference.Book if reference is not None else None
    if book_num != _state['prev_book']:
        _flush_unclosed(_state['prev_book'])
        _state['prev_book'] = book_num

    book_label = _book_label(book_num)
    _mx_ch = getattr(reference, 'Chapter', 0) if reference is not None else 0
    _mx['carry'] = _mx_chapter_carry(book_num, _mx_ch)
    _mx['raw'] = text
    _mx['book'] = book_num
    _mx['chapter'] = _mx_ch
    text = _blank_inline(text)
    cm = CHAPTER_RE.search(text)
    _mx['text'] = text
    _mx['poetry'] = _mx_poetry_marks(text, cm)
    chapter_label = cm.group(1) if cm else u'?'
    verse_positions = _verse_positions(text)
    para_starts = _paragraph_start_positions(text)
    if _continue_at_chapter and cm:
        # This project's ContinueAt setting includes "c" -- a quotation may
        # continue right at the start of a new chapter (common in poetry-
        # heavy books), a position the generic marker set never checks.
        para_starts.add(_skip_markers_and_space(text, cm.end()))

    line_starts = set(para_starts)
    for start, _v in verse_positions:
        line_starts.add(_skip_markers_and_space(text, start))

    # Positions immediately following a "\m" marker specifically (see
    # MARGIN_MARKER_RE) -- used to tell a dash that's CONTINUING/CLOSING an
    # already-open dash-quote across an embedded citation apart from a dash
    # that's genuinely opening new dialogue at an ordinary paragraph break.
    margin_starts = set(
        _skip_markers_and_space(text, m.end()) for m in MARGIN_MARKER_RE.finditer(text))

    # Positions immediately following a poetry marker (\q, \q1, \q2, ...).
    # These are typographic sub-line breaks for laid-out verse, not paragraph/
    # speaker breaks -- crossing one must not implicitly finish a still-open
    # dash-quotation (e.g. an embedded OT citation quoted across several \q#
    # lines inside an ongoing dash-opened speech; see the boundary sweep
    # below).
    poetry_starts = set(
        _skip_markers_and_space(text, m.end()) for m in POETRY_MARKER_RE.finditer(text))

    # Neither a poetry sub-line break nor a "\m" margin-paragraph continuation
    # ends an open dash-quotation by itself -- "\m" is USFM's marker for
    # continuing the SAME paragraph without a new first-line indent (e.g. a
    # narrative attribution clause like "...it is written." following an
    # embedded citation), not a new paragraph/speaker turn the way "\p" is.
    # Nor does a heading between paragraphs (see HEADING_MARKER_RE): the
    # quotation goes on in the paragraph after it, which needs the continuer.
    body_starts = set(
        _skip_markers_and_space(text, m.end()) for m in PARAGRAPH_MARKER_RE.finditer(text))
    heading_starts = set(
        _skip_markers_and_space(text, m.end())
        for m in HEADING_MARKER_RE.finditer(text)) - body_starts
    # But a paragraph ContinueAt names after another ("b/q1": a poetry line
    # after a blank line) is a new paragraph: a dash quotation ends there
    # unless it starts with the continuer. (Quotations opened with a mark
    # are not reported there: PDT15 DEU 27:14-26 sets a speech out in "\pi"
    # paragraphs without continuers, and dropping it there made every
    # continuer of DEU 28 look like one with nothing open.)
    transition_starts = _transition_starts(text, cm)
    if _mx_options_on:
        transition_starts = set(x for x in transition_starts if not _mx_in_poetry(x))
    non_terminating_starts = (poetry_starts | margin_starts | heading_starts) - transition_starts

    # New prose paragraphs, where open quotations must show their continuers
    # (see _close_unfinished); only in projects that use continuers.
    if _continuers_expected():
        prose_starts = set(
            _skip_markers_and_space(text, m.end())
            for m in PROSE_PARAGRAPH_RE.finditer(text)
            if _expects_continuer(m.group(1), _continue_at_single_markers)) - non_terminating_starts
        # The first paragraph of a chapter, prose or poetry, when ContinueAt
        # says so ("c/q1" in PDT15 and DBTALP; a single "p" covers "\p"): a
        # quotation that goes on from the chapter before must show its
        # continuers there. (ZTG has no "c": Job's speeches go on into the
        # next chapter's poetry without them.)
        if cm:
            for pm in PARAGRAPH_MARKER_RE.finditer(text, cm.end()):
                name = text[pm.start() + 1:pm.end()]
                if any(x == u'c' and _expects_continuer(name, frozenset([y]))
                       for x, y in _continue_at_pairs):
                    first = _skip_markers_and_space(text, pm.end())
                    prose_starts.add(first)
                    non_terminating_starts.discard(first)
                break
    else:
        prose_starts = set()

    def ref_at(offset):
        v = _verse_at(verse_positions, offset)
        return u'{0} {1}:{2}'.format(book_label, chapter_label, v)
    _mx['ref_at'] = ref_at

    # Paragraph-marker boundaries in position order, used to finish a still-
    # open dash-quotation "at the end of the paragraph" it opened in.
    boundary_positions = sorted(para_starts)
    bi = 0
    nb = len(boundary_positions)

    # Advanced past whenever a multi-level continuer run (see
    # _match_continuer_run) consumes more than one character, so those
    # already-recorded characters aren't reprocessed as fresh opens/closes.
    skip_until = 0

    for m in CHAR_RE.finditer(text):
        i = m.start()
        if i < skip_until:
            continue
        end = m.end()
        c = m.group()
        if _state['stack'] and all(e.get('implicit') for e in _state['stack']):
            _state['stack'] = []

        # A paragraph boundary strictly before this match means we've moved
        # past the paragraph the open dash-quote (if any) started in -- finish
        # it here. A boundary located exactly at `i` is left to the dash/quote
        # handling below, which takes precedence at that position (e.g. a
        # fresh dash-open or a continuer) -- but still consume it here so it
        # isn't mistaken for a boundary crossed later, by a subsequent match
        # still within the same paragraph.
        while bi < nb and boundary_positions[bi] < i:
            # A boundary that is only a poetry sub-line break or a "\m"
            # margin-paragraph continuation doesn't end an open dash-quotation
            # -- see non_terminating_starts above.
            if boundary_positions[bi] not in non_terminating_starts:
                _finish_open_dash()
                if _DASH_ON_STACK:
                    _end_dash_quotes(book_num, ref_at(boundary_positions[bi]))
            # A new prose paragraph that starts with no quotation mark at
            # all while quotations are open: they were not closed.
            if boundary_positions[bi] in prose_starts:
                if _state['stack']:
                    _close_unfinished(book_num, ref_at(boundary_positions[bi]))
                else:
                    # A second paragraph without the dropped quotations'
                    # continuers: they are not going on after all.
                    _state['dropped'] = []
            bi += 1
        # A paragraph that starts with this very mark (left to the handling
        # below, which first tries it as a continuer).
        new_paragraph = (bi < nb and boundary_positions[bi] == i and
                         i not in non_terminating_starts)
        if bi < nb and boundary_positions[bi] == i:
            bi += 1

        ref = ref_at(i)
        snippet = _snippet(text, i, end, c)

        if _DASH_ON_STACK and c in _dash_chars:
            skip_until = max(skip_until, _stack_dash(
                text, i, end, c, ref, snippet, new_paragraph,
                line_starts, margin_starts, prose_starts, book_num, ref_at))
            continue

        if c in _dash_chars:
            next_c = _next_nonspace_from(text, end)
            prev_c = _prev_nonspace(text, i)
            # A dash opens dialogue either at a paragraph/verse start, or
            # right after a colon introducing quoted speech within the same
            # line (e.g. Spanish "le dijo:" followed by an em dash and an
            # inverted question mark). Either way it's commonly followed
            # by a word, or by a Spanish inverted ?/! before one.
            is_dialogue_position = (i in line_starts) or (prev_c == u':')
            if i in margin_starts and _state['dash_open']:
                # A dash right after "\m" while a dash-quote is already open
                # is that quote's own closing attribution continuing after
                # an embedded citation (e.g. YUI MAT 4:6: a Psalm citation
                # via "\q1" lines, then a "\m" line closing v6's dash-quote)
                # -- not a fresh dialogue opening. Falls through to the
                # explicit-closing-dash branch below instead.
                is_dialogue_position = False
            follows_ok = _is_word_char(next_c) or (next_c is not None and next_c in _OPENER_FOLLOW_PUNCT)
            if is_dialogue_position and follows_ok:
                # A fresh dash-opening always ends whatever dash-quote was
                # still open (a new speaker turn implicitly ends the previous
                # one, even within the same paragraph).
                if _state['dash_open']:
                    _finish_open_dash()
                _state['dash_open'] = {'char': c, 'ref': ref, 'level': _dash_open_levels.get(c)}
                _record(i, end, c, 'dash_dialogue', ref, snippet)
            elif _state['dash_open']:
                # A dash appearing later, not itself a dialogue-opening
                # position, while a dash-quote is open: treat it as an
                # explicit closing dash (e.g. Spanish dash-quoted dialogue
                # with a second em dash before the attribution verb)
                # rather than waiting for the implicit end-of-paragraph finish.
                opened = _state['dash_open']
                pair = (opened['char'], c)
                lvl_dict = _level_usage.setdefault(1, {})
                lvl_dict[pair] = lvl_dict.get(pair, 0) + 1
                _state['dash_open'] = None
                _record(i, end, c, 'dash_closing', ref, snippet)
            # Anything else (a dash not opening/closing a quotation, e.g. a
            # parenthetical aside) isn't quotation-relevant and isn't tallied.
            continue

        # Quote character candidate for a paragraph-break continuer. When
        # Settings.xml tells us exactly what this project's continuer looks
        # like for a level, trust it EXCLUSIVELY rather than also accepting
        # any generic closer-family (Pf) character -- otherwise a project
        # whose continuer differs from its closer (e.g. DBTALP: continuer
        # is the opening curly double-quote, closer is the closing curly
        # double-quote) has its genuine closing quote swallowed here as a
        # false continuer every time it lands on a paragraph-start
        # position, permanently leaking one open quote per occurrence instead
        # of popping the stack. The generic closer-family guess is only used
        # as a fallback when Settings.xml doesn't cover this level at all.
        #
        # More than one currently-open level can each show their own
        # continuer together at the SAME paragraph break (e.g. DBTALP's
        # opening curly double-quote then opening curly single-quote --
        # outer level-1 continuer, then inner level-2 continuer),
        # so match a whole run against the stack (outer to inner), not just
        # the single top-of-stack level.
        if i in para_starts:
            if _state['stack']:
                run = _match_continuer_run(text, i, _state['stack'])
                if run:
                    for r_char, r_start, r_end in run:
                        _record(r_start, r_end, r_char, 'continuer_reasonable',
                                 ref_at(r_start), _snippet(text, r_start, r_end, r_char))
                    skip_until = run[-1][2]
                    continue
                if new_paragraph and _DASH_ON_STACK:
                    # Dash quotations end with their paragraph.
                    _end_dash_quotes(book_num, ref)
                if i in prose_starts and _state['stack']:
                    # Not the continuers of what is open: those quotations
                    # were not closed before this paragraph. This mark is
                    # then judged with nothing open, as below.
                    _close_unfinished(book_num, ref)
            elif _state['dropped']:
                # The continuers of quotations dropped at an earlier
                # paragraph (see _close_unfinished): they go on from here.
                run = _match_continuer_run(text, i, _state['dropped'])
                if run:
                    for r_char, r_start, r_end in run:
                        _record(r_start, r_end, r_char, 'continuer_reasonable',
                                 ref_at(r_start), _snippet(text, r_start, r_end, r_char))
                    _state['stack'] = _state['dropped']
                    _state['dropped'] = []
                    skip_until = run[-1][2]
                    continue
                if i in prose_starts:
                    _state['dropped'] = []
            if _state['stack']:
                pass
            elif _state['dash_open']:
                # A dash-opened quote isn't on `_state['stack']`, but if
                # Settings.xml declares that dash as a valid alternate
                # opener for a level (see `_dash_open_levels`), the SAME
                # continuer that level configures for its curly-quote form
                # is just as valid a reminder that the dash-quote is still
                # open (e.g. YUI: dash-opened level 1, continuer is the
                # closing curly double-quote -- MAT 12:39 opens with an em
                # dash, MAT 12:40 continues with a closing curly double-quote
                # after a paragraph break). Only this exact configured
                # continuer is accepted; anything else falls through to the
                # same generic-closer labeling as when nothing is open at
                # all, unchanged for projects with no such alternation
                # (e.g. PDT15, where `dash_level` is always None).
                dash_level = _state['dash_open'].get('level')
                cfg = _effective_configured_for_level(dash_level) if dash_level else None
                if cfg and c in _continuers_for(cfg, _state['dash_open']['char']):
                    _record(i, end, c, 'continuer_reasonable', ref, snippet)
                    continue
                if _char_role(c) == u'close':
                    _record(i, end, c, _mx_continuer_kind(i, c), ref, snippet)
                    continue
            elif _char_role(c) == u'close':
                # Nothing is open, so nothing here mutates the stack either
                # way -- this is purely a reporting label (continuer vs.
                # closer_orphan). The `_char_role(c) == u'close'` gate is
                # required, not just a refinement: an opener-family character
                # (e.g. DBTALP's opening curly double-quote, which is also
                # its own continuer) must always fall through unconditionally
                # to the normal opener logic below when nothing is open --
                # an ordinary new
                # quotation starting here is far more common than a stray
                # continuer, and mislabeling it here would mean it never gets
                # pushed at all, silently dropping a real opener.
                _record(i, end, c, _mx_continuer_kind(i, c), ref, snippet)
                continue

        # Mid-word-ness (e.g. an apostrophe/elision mark) is defined by having
        # NO space on either side -- check immediate adjacency, not the
        # whitespace-skipping neighbors used below for opener/closer context.
        # U+2019 in particular is formally Pf (a "closer") but is at least as
        # often just an apostrophe, so this check must take priority over the
        # Unicode-category role.
        immediate_prev = text[i - 1] if i > 0 else None
        immediate_next = text[end] if end < len(text) else None

        if _is_word_char(immediate_prev) and _is_word_char(immediate_next):
            role = u'midword'
        else:
            prev_c = _prev_nonspace(text, i)
            next_c = _next_nonspace_from(text, end)
            prev_word = _is_word_char(prev_c)
            next_word = _is_word_char(next_c)
            next_num = _is_digit(next_c)
            # Not a verse or chapter number ("\v 19 " then a quote).
            prev_num = _is_digit(prev_c) and i not in line_starts
            role = _char_role(c)
            if role == u'ambiguous':
                if prev_word and not next_word:
                    role = u'close'
                elif next_word and not prev_word:
                    role = u'open'
                elif not prev_word and not next_word and next_num and not prev_num and c != u'>':
                    role = u'open'
                elif not prev_word and not next_word and prev_num and not next_num and c != u'<':
                    role = u'close'
                else:
                    role = u'unusual'

        if role == u'open':
            opens_ok = (next_word or next_num or
                        (next_c is not None and next_c in _quote_chars) or
                        (next_c is not None and next_c in _OPENER_FOLLOW_PUNCT))
            if opens_ok:
                _mx_poetry_open(i, end, c, ref, snippet)
                _state['stack'].append({
                    'char': c, 'level': len(_state['stack']) + 1, 'ref': ref,
                })
                _mx_after_push(i, end, c, ref, snippet)
                _record(i, end, c, 'opener_reasonable', ref, snippet)
            else:
                _record(i, end, c, 'other_unusual', ref, snippet)
        elif role == u'close':
            if (_state['stack'] and not _state['stack'][-1].get('dash') and
                    not _state['stack'][-1].get('implicit')):
                opened = _state['stack'].pop()
                lvl = opened['level']
                _mx_check_close(i, end, c, opened, ref, snippet)
                pair = (opened['char'], c)
                lvl_dict = _level_usage.setdefault(lvl, {})
                lvl_dict[pair] = lvl_dict.get(pair, 0) + 1
                _record(i, end, c, 'closer_reasonable', ref, snippet)
            elif _state['stack'] and _dash_closes(_state['stack'][-1], c):
                # The closing mark Settings.xml gives the dash's level (YUI:
                # the closing curly double quote) ends the dash quotation.
                opened = _state['stack'].pop()
                lvl_dict = _level_usage.setdefault(opened['level'], {})
                lvl_dict[(opened['char'], c)] = lvl_dict.get((opened['char'], c), 0) + 1
                _record(i, end, c, 'closer_reasonable', ref, snippet)
            elif _state['dash_open'] and _dash_closes(_state['dash_open'], c):
                # Settings.xml pairs this dash with this closing mark
                # (YUI/KOG_U: "curly|dash" opens and the closing curly
                # quote closes), so it ends the dash-opened quotation.
                opened = _state['dash_open']
                lvl_dict = _level_usage.setdefault(1, {})
                lvl_dict[(opened['char'], c)] = lvl_dict.get((opened['char'], c), 0) + 1
                _state['dash_open'] = None
                _record(i, end, c, 'closer_reasonable', ref, snippet)
            elif _state['dropped']:
                # Closes a quotation dropped at an earlier paragraph, which
                # is already reported there (see _close_unfinished).
                opened = _state['dropped'].pop()
                pair = (opened['char'], c)
                lvl_dict = _level_usage.setdefault(opened['level'], {})
                lvl_dict[pair] = lvl_dict.get(pair, 0) + 1
                _record(i, end, c, 'closer_reasonable', ref, snippet)
            else:
                _record(i, end, c, 'closer_orphan', ref, snippet)
        elif role == u'midword':
            _record(i, end, c, 'midword_possible_apostrophe', ref, snippet)
        else:
            _record(i, end, c, 'other_unusual', ref, snippet)

    # Finish a still-open dash-quote at any paragraph boundary remaining
    # after the last quote/dash character match in this chapter.
    while bi < nb:
        if boundary_positions[bi] not in non_terminating_starts:
            _finish_open_dash()
            if _DASH_ON_STACK:
                _end_dash_quotes(book_num, ref_at(boundary_positions[bi]))
        if boundary_positions[bi] in prose_starts:
            if _state['stack']:
                _close_unfinished(book_num, ref_at(boundary_positions[bi]))
            else:
                _state['dropped'] = []
        bi += 1


def checkChapter(reference, text, lastChapter):
    # A bug in our own logic must never reach checkAllChapters's exception
    # handler -- that handler mixes byte strings and unicode in a bare
    # print, which has been observed (KOG_U New Testament) to crash on
    # non-ASCII content and mask whatever the real, original exception was.
    # Catching it here, logging it ourselves (see _log_crash), and letting
    # the scan continue to the next chapter keeps this check's own bugs
    # from taking down the entire run and losing the actual error.
    try:
        _checkChapter_impl(reference, text, lastChapter)
    except Exception as e:
        book_num = reference.Book if reference is not None else None
        book_label = _book_label(book_num)
        cm = CHAPTER_RE.search(text) if text else None
        chapter_label = cm.group(1) if cm else u'?'
        _log_crash(book_label, chapter_label, e)


# ---------------------------------------------------------------------------
# HTML report
# ---------------------------------------------------------------------------

def _fmt_char(c):
    if len(c) == 1:
        return u'{0} (U+{1:04X})'.format(_he(c), ord(c))
    return _he(c)


def _fmt_pair(open_c, close_label, n):
    # Descriptive labels (e.g. "(no closing dash)") get a separating space;
    # a real character pair is shown run together (e.g. a guillemet pair).
    sep = u' ' if close_label.startswith(u'(') else u''
    return u'{0}{1}{2} &times; {3}'.format(_he(open_c), sep, _he(close_label), n)


def _level_openers_and_closers(pairs):
    """Group a level's {(open, close): count} dict by opener, picking each
    opener's most frequent closer. Returns (openers, closers), positionally
    aligned lists -- e.g. a left guillemet and an em dash as openers, paired
    with a right guillemet and an empty string as closers, where an empty
    string means that opener has no explicit closer (e.g. a dash-quote,
    which finishes implicitly at the end of its paragraph)."""
    by_opener = {}
    for (o, cl), n in pairs.items():
        d = by_opener.setdefault(o, {})
        d[cl] = d.get(cl, 0) + n
    ranked = sorted(by_opener.items(), key=lambda kv: (-sum(kv[1].values()), kv[0]))
    openers, closers = [], []
    for o, close_counts in ranked:
        dominant = min(close_counts.items(), key=lambda kv: (-kv[1], kv[0]))[0]
        openers.append(o)
        closers.append(u'' if dominant == _DASH_NO_CLOSER else dominant)
    return openers, closers


def _count_cell(count, bucket):
    """Renders a Section-1 summary-table count cell, highlighted (reusing
    the same .warn style as Section 2's mismatch rows) whenever the count is
    nonzero AND the bucket is an actual anomaly (_WARN_BUCKETS) -- normal-
    usage columns like opener/closer/continuer counts are always heavily
    nonzero and would swamp the highlight if included."""
    css_class = u' class="warn"' if (bucket in _WARN_BUCKETS and count) else u''
    return u'<td{0}>{1}</td>'.format(css_class, count)


def _found_html(text, n):
    # A count of problems shown in yellow when there is at least one.
    if n:
        return u'<mark class="found">{0}</mark>'.format(text)
    return text


def _examples_html(key, label=None, problem=False):
    lst = _examples.get(key, [])
    if not lst:
        return u''
    rows = u''.join(
        u'<li>{0} &mdash; <code>{1}</code></li>'.format(_ref_link(_he(ref), _goto(ref)), _he(snippet))
        for ref, snippet in lst
    )
    heading = label if label else u'Examples'
    summary = u'{0} ({1} shown)'.format(_he(heading), len(lst))
    if problem:
        summary = _found_html(summary, len(lst))
    return u'<details><summary>{0}</summary><ul>{1}</ul></details>'.format(summary, rows)


def write_html_report(html_path, project_name):
    lines = []
    lines.append(u'<!DOCTYPE html>')
    lines.append(u'<html><head><meta charset="utf-8">')
    lines.append(u'<title>Mexico Quotation Examiner &ndash; {0}</title>'.format(_he(project_name)))
    lines.append(u'<style>')
    lines.append(u'body{font-family:sans-serif;font-size:13px}')
    lines.append(u'table{border-collapse:collapse;margin-bottom:12px}')
    lines.append(u'th,td{border:1px solid #bbb;padding:3px 8px;vertical-align:top}')
    lines.append(u'th{background:#ddd}')
    lines.append(u'.warn{background:#ffd0d0}')
    lines.append(u'code{white-space:pre-wrap}')
    lines.append(u'h2{margin-top:28px}')
    lines.append(u'mark.found{background:#ff0;font-weight:bold;padding:0 2px}')
    lines.append(u'</style></head><body>')
    lines.append(u'<h1>Mexico Quotation Examiner</h1>')
    if _links_on:
        lines.append(_ptx_goto.hint_html())
    lines.append(u'<p>Project: <b>{0}</b></p>'.format(_he(project_name)))

    # --- Section 1: character summary ---------------------------------
    lines.append(u'<h2>1. Character usage summary</h2>')
    buckets = [
        ('opener_reasonable', 'Opener'), ('closer_reasonable', 'Closer'),
        ('continuer_reasonable', 'Continuer'), ('continuer_suspicious', 'Continuer (suspicious)'),
        ('closer_orphan', 'Closer (no opener)'), ('midword_possible_apostrophe', 'Mid-word (poss. apostrophe)'),
        ('dash_dialogue', 'Dialogue dash (opener)'), ('dash_closing', 'Dialogue dash (explicit closer)'),
        ('other_unusual', 'Other/unusual'),
    ]
    lines.append(u'<table><tr><th>Character</th><th>Total</th>' +
                 u''.join(u'<th>{0}</th>'.format(label) for _key, label in buckets) + u'</tr>')
    for c in sorted(_stats.keys()):
        st = _stats[c]
        total = sum(st.values())
        lines.append(u'<tr><td>{0}</td><td>{1}</td>'.format(_fmt_char(c), total))
        for key, _label in buckets:
            lines.append(_count_cell(st.get(key, 0), key))
        lines.append(u'</tr>')
    lines.append(u'</table>')

    # --- Section 2: configured vs. actual -----------------------------
    lines.append(u'<h2>2. Configured quotation settings vs. actual usage found in text</h2>')
    _all_levels = sorted(set(_level_usage.keys()) | set(_configured_by_level.keys()))
    if not _all_levels:
        lines.append(u'<p><i>No quotation marks were found in the scanned text.</i></p>')
    else:
        if not _configured_levels:
            lines.append(u'<p><i>No Quotation settings found in Settings.xml for this project '
                          u'&mdash; showing actual usage only.</i></p>')
        else:
            lines.append(u'<p><i>&ldquo;Configured continuer&rdquo; is what this project\'s '
                          u'Settings.xml declares; the other columns show what was actually '
                          u'found while scanning the text. A mismatch does not necessarily mean '
                          u'an error &mdash; it means the text does not follow the configured '
                          u'setting.</i></p>')
        lines.append(u'<table><tr><th>Level</th><th>Openers found</th><th>Closes with</th>'
                      u'<th>Configured continuer</th><th>Matches configured pair?</th></tr>')
        for lvl in _all_levels:
            actual = _level_usage.get(lvl, {})
            openers, closers = _level_openers_and_closers(actual)
            openers_str = u'|'.join(_he(o) for o in openers) if openers else u'(none found)'
            closers_str = u'|'.join(_he(c) for c in closers)
            cfg = _configured_by_level.get(lvl)
            if cfg:
                continuer_str = _he(cfg['continuer']) if cfg['continuer'] else u'(none configured)'
                matches = any(o in cfg['opens'] and cl in cfg['closes']
                              for (o, cl) in actual)
                css = u'' if (not actual or matches) else u' class="warn"'
                match_text = u'-' if not actual else (u'yes' if matches else u'no')
            else:
                continuer_str = u'(not configured)'
                css = u''
                match_text = u'n/a'
            lines.append(
                u'<tr{0}><td>{1}</td><td>{2}</td><td>{3}</td><td>{4}</td><td>{5}</td></tr>'.format(
                    css, lvl, openers_str, closers_str, continuer_str, match_text))
        lines.append(u'</table>')
        lines.append(u'<p><i>When a level lists more than one opener, the continuer applies to '
                      u'whichever opener began the quotation, not to a specific one.</i></p>')
        for cfg in _configured_levels:
            dash = cfg.get('dash_opener')
            if not dash:
                continue
            own = [d for d in _dash_closers(cfg, dash) if d in _dash_chars]
            conts = u' '.join(_he(x) for x in _continuers_for(cfg, dash))
            if own:
                close_text = u'closes with {0} or at the end of its paragraph'.format(_he(own[0]))
            else:
                close_text = u'ends at the end of its paragraph'
            if conts:
                close_text += u', unless the next paragraph starts with the continuer {0}'.format(conts)
            lines.append(u'<p><i>Settings.xml also lists {0} as an opener of level {1}: a quotation '
                          u'opened with it {2}. Quotations inside it are level {3} and deeper.</i></p>'.format(
                              _fmt_char(dash), cfg['level'], close_text, cfg['level'] + 1))

    lines.extend(_mx_section_html())
    lines.extend(_mx_rules_html())

    # --- Section 3: unclosed / orphan quotes ----------------------------
    lines.append(u'<h2>3. Unclosed and orphaned quotation marks</h2>')
    if _unclosed:
        lines.append(u'<p><i>Each line is a quotation that was opened and not closed. Look near that '
                      u'verse for a missing closing mark, an opening mark typed where a closing one '
                      u'belongs, or a new paragraph that goes on with the quotation but does not '
                      u'start with the continuer.</i></p>')
        lines.append(u'<p><b>{0}</b></p>'.format(_found_html(
            u'{0} unclosed quotation(s)'.format(len(_unclosed)), len(_unclosed))))
        books = []
        by_book = {}
        for u in _unclosed:
            if u['book'] not in by_book:
                books.append(u['book'])
                by_book[u['book']] = []
            by_book[u['book']].append(u)
        for book in books:
            items = by_book[book]
            shown = items[:_max_examples]
            rows = []
            for u in shown:
                if u['next_para_ref']:
                    where = u'no closing mark, and the next paragraph ({0}) does not start with the continuer'.format(
                        _ref_link(_he(u['next_para_ref']), _goto(u['next_para_ref'])))
                else:
                    where = u'not closed before the end of the book'
                rows.append(u'<li>{0}: {1} opened here (level {2}), {3}</li>'.format(
                    _ref_link(_he(u['opened_ref']), _goto(u['opened_ref'])),
                    _fmt_char(u['char']), u['level'], where))
            more = u'' if len(items) <= len(shown) else u'<li>+{0} more not shown.</li>'.format(
                len(items) - len(shown))
            lines.append(u'<details><summary>{0}</summary><ul>{1}{2}</ul></details>'.format(
                _found_html(u'{0}: {1} unclosed'.format(_he(book), len(items)), len(items)),
                u''.join(rows), more))
    else:
        lines.append(u'<p>No unclosed quotations found.</p>')
    orphan_any = False
    for c in sorted(_stats.keys()):
        html = _examples_html((c, 'closer_orphan'), u'{0} used as a closer with no matching opener'.format(_fmt_char(c)), True)
        if html:
            orphan_any = True
            lines.append(html)
    if not orphan_any:
        lines.append(u'<p>No orphaned closers found.</p>')

    # --- Section 4: continuers ------------------------------------------
    lines.append(u'<h2>4. Continuers (quote repeated at the start of a new paragraph/poetry line)</h2>')
    for c in sorted(_stats.keys()):
        html = _examples_html((c, 'continuer_reasonable'), u'{0} used as a reasonable continuer'.format(_fmt_char(c)))
        if html:
            lines.append(html)
    lines.append(u'<p><b>Suspicious continuers</b> &mdash; a closing-type character at the very start '
                  u'of a paragraph/poetry line with no quotation currently open:</p>')
    susp_any = False
    for c in sorted(_stats.keys()):
        html = _examples_html((c, 'continuer_suspicious'), u'{0} at paragraph start with nothing open'.format(_fmt_char(c)), True)
        if html:
            susp_any = True
            lines.append(html)
    if not susp_any:
        lines.append(u'<p>None found.</p>')

    # --- Section 5: unusual placements -----------------------------------
    lines.append(u'<h2>5. Unusual placements</h2>')
    unusual_any = False
    for c in sorted(_stats.keys()):
        html = _examples_html((c, 'other_unusual'), u'{0} in an unexpected position'.format(_fmt_char(c)), True)
        if html:
            unusual_any = True
            lines.append(html)
    if not unusual_any:
        lines.append(u'<p>No unusual placements found.</p>')

    lines.append(u'</body></html>')
    html = u'\n'.join(lines)
    open_path = html_path.encode('mbcs') if isinstance(html_path, type(u'')) else html_path
    with open(open_path, 'wb') as f:
        f.write(html.encode('utf-8'))


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

checking.checkAllChapters(checkChapter)
_flush_unclosed(_state['prev_book'])
_mx_report_minority()

_directory = _project_directory()
_links_on = _ptx_goto is not None and _ptx_goto.enabled(_directory)
if _directory:
    _html_path = _shared_report_path(_directory, u'MexicoQuotationExaminerReport.html')
    write_html_report(_html_path, Project)
    os.startfile(_html_path)
    sys.stdout.write(_paratext_list_safe(u'# Report written to {0}\n'.format(_html_path)))
    _total_chars = sum(sum(st.values()) for st in _stats.values())
    _total_unusual = sum(
        st.get('other_unusual', 0) + st.get('midword_possible_apostrophe', 0) +
        st.get('closer_orphan', 0) + st.get('continuer_suspicious', 0)
        for st in _stats.values())
    sys.stdout.write(_paratext_list_safe(
        u'# {0} quotation/dash characters scanned, {1} flagged for review, '
        u'{2} quotation(s) not closed\n'.format(_total_chars, _total_unusual, len(_unclosed))))
else:
    sys.stdout.write(_paratext_list_safe(u'# Error: could not determine project directory; no report written.\n'))

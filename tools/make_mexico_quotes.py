# -*- coding: utf-8 -*-
"""Makes the Mexico Quotation Examiner from the regular Quotation Examiner.

    python CMS\\tools\\make_mexico_quotes.py

Some teams in Mexico take the text of poetry lines (\\q, \\q1..., \\qm...) as a
level-1 quotation, so a quotation that starts in a poetry line with nothing
else open uses the level-2 marks (ZPVRV PSA 2:6-7). They do so only sometimes
(nlv mostly does not), so the copy judges each such quotation by its first
mark, counts both ways, and reports the ones that follow the less-used way.

The regular check is the source: this script copies
    CMS\\quotation_examiner\\quotation_examiner.py  (English)
    CMS\\Spanish_Tools\\quotation_examiner_sp.py    (Spanish)
and applies the changes below at fixed places (anchors). It stops when an
anchor is not found exactly once, so a later change to the regular check
cannot slip by: rerun it after every change to the Quotation Examiner.

It writes CMS\\quotation_examiner_mexico\\mexico_quotation_examiner[_sp].py,
.cms and .rtf (UTF-8 with BOM, CRLF; the .rtf in cp1252 with escapes). The
regular check's files are never changed. Not in the installer or the Phils
Checks bundle (the user's choice, 2026-12-15).
"""
import io
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
CMS = os.path.dirname(HERE)
OUT = os.path.join(CMS, 'quotation_examiner_mexico')

LANGS = {
    'en': {
        'py': os.path.join(CMS, 'quotation_examiner', 'quotation_examiner.py'),
        'cms': os.path.join(CMS, 'quotation_examiner', 'quotation_examiner.cms'),
        'rtf': os.path.join(CMS, 'quotation_examiner', 'quotation_examiner.rtf'),
        'name': 'mexico_quotation_examiner',
        'ascii': True,
    },
    'es': {
        'py': os.path.join(CMS, 'Spanish_Tools', 'quotation_examiner_sp.py'),
        'cms': os.path.join(CMS, 'Spanish_Tools', 'quotation_examiner_sp.cms'),
        'rtf': os.path.join(CMS, 'Spanish_Tools', 'quotation_examiner_sp.rtf'),
        'name': 'mexico_quotation_examiner_sp',
        'ascii': False,
    },
}

# ---------------------------------------------------------------------------
# Texts. MSG_* go to Paratext's results list and must stay ASCII (see
# _WARN_MESSAGES in quotation_examiner.py).
# ---------------------------------------------------------------------------

TEXT = {
    'en': {
        'report_file': u'MexicoQuotationExaminerReport.html',
        'old_report_file': u'QuotationExaminerReport.html',
        'old_title': u'Quotation Examiner',
        'title': u'Mexico Quotation Examiner',
        'h2': u'2b. Quotations in poetry (Mexico rule)',
        'intro': (u'With the Mexico rule, the text of poetry lines (\\q, \\q1, \\q2..., \\qm...) counts as a '
                  u'level-1 quotation. A quotation that starts in a poetry line with no other quotation '
                  u'open is judged by its first mark: a level-2 mark ({l2}) means the poetry is taken as '
                  u'level 1, so this quotation is level 2 and the quotations inside it are level 3; a '
                  u'level-1 mark ({l1}) means the usual way (level 1). Not counted here: quotations inside '
                  u'a speech that is already open, poetry that follows a paragraph starting with a '
                  u'dialogue dash (taken as part of that speech), and dialogue dashes.'),
        'noconfig': (u'Settings.xml does not give both level-1 and level-2 quotation marks, so the Mexico '
                     u'rule could not be applied.'),
        'same': (u'Settings.xml gives the same marks to level 1 and level 2, so the two ways cannot be '
                 u'told apart.'),
        'none': u'No quotation starts in a poetry line with nothing else open.',
        'col_book': u'Book',
        'col_mexico': u'Level-2 mark (Mexico rule)',
        'col_usual': u'Level-1 mark (usual way)',
        'total': u'Total',
        'most_mexico': (u'Most of these quotations follow the Mexico rule. The {n} that start with a '
                        u'level-1 mark are listed below and in Paratext\'s results list, so they can be '
                        u'made the same.'),
        'most_usual': (u'Most of these quotations follow the usual way. The {n} that start with a '
                       u'level-2 mark (Mexico rule) are listed below and in Paratext\'s results list, so '
                       u'they can be made the same.'),
        'tie': (u'Both ways are used equally often, so none is reported in Paratext\'s results list. '
                u'Choose one and make the others the same.'),
        'all_mexico': u'All of them follow the Mexico rule.',
        'all_usual': u'All of them follow the usual way.',
        'det_mexico': u'Start with a level-2 mark (Mexico rule)',
        'det_usual': u'Start with a level-1 mark (usual way)',
        'more': u'+{0} more not shown.',
        'msg_usual': u'Poetry quotation starts at level 1; most here start at level 2 (Mexico rule)',
        'msg_mexico': u'Poetry quotation starts at level 2 (Mexico rule); most here start at level 1',
        'stdout': u'# {0} poetry quotation(s) do not follow the way most poetry quotations here are marked\n',
        # .cms
        # Team rules (options MxLevel1Openers, MxMarksAfterDashOrPoetry, MxContinuer)
        'h2c': u'2c. Team quotation rules (options of this check)',
        'rules_intro': (u'These rules come from this check\'s options and are used instead of Settings.xml '
                        u'where they differ. Level-1 openers that are dashes have no closing mark: such a '
                        u'speech ends with its paragraph unless the next paragraph starts with the '
                        u'continuer. Each quotation directly inside a level-1 quotation is checked against '
                        u'the marks its level-1 quotation calls for.'),
        'rule_l1': u'Level 1 opens with:',
        'rule_after': u'Inside a dash speech or poetry, level 2 uses:',
        'rule_l2mark': u'Inside a level-1 quotation mark, level 2 uses (Settings.xml):',
        'rule_cont': u'Continuer (one mark for all open quotations):',
        'kind_dash': u'Inside a dash speech',
        'kind_poetry': u'Inside poetry (level 1)',
        'kind_mark': u'Inside a level-1 quotation mark',
        'col_kind': u'Level-2 quotation',
        'col_opener': u'Opens with',
        'col_count': u'Count',
        'col_ok': u'Follows the rules?',
        'yes': u'yes',
        'no': u'no',
        'cont_found': u'Paragraphs continuing a quotation with the continuer:',
        'bad_head': u'Marks that do not follow these rules',
        'bad_open': u'opens with {0}; should be {1}',
        'bad_close': u'closes with {0}; should be {1}',
        'bad_none': u'All level-2 quotations follow these rules.',
        'cont_settings': u'Paragraphs continuing a quotation with another mark (Settings.xml\'s continuer, \u00bb, \u201d...):',
        'bad_cont': u'continues the quotation with {0}; should be {1}',
        'msg_wrong_cont': u'Paragraph continues the quotation with a mark other than the one set in MxContinuer',
        'msg_open_dash': u'Inside a dash speech or poetry this quotation should open with the mark set in MxMarksAfterDashOrPoetry',
        'msg_open_mark': u'Inside a level-1 quotation mark this quotation should use the level-2 marks of Settings.xml',
        'msg_close': u'Closing mark does not match the marks this quotation should use',
        'opt': [
            (u'MxLevel1Openers', u'Team rules: level-1 opening marks',
             u'Leave empty to use Settings.xml. Otherwise the marks that open a level-1 quotation, each '
             u'separated by a space, dashes included (a dash speech has no closing mark and ends with its '
             u'paragraph unless the next paragraph starts with the continuer). Orizaba Nahuatl (nlv): “ ― —'),
            (u'MxMarksAfterDashOrPoetry', u'Team rules: level-2 marks inside a dash speech or poetry',
             u'Leave empty to use Settings.xml. Otherwise the opening and closing mark, separated by a '
             u'space, of a quotation directly inside a dash speech or a poetry line. Inside a level-1 '
             u'quotation mark, Settings.xml\'s level 2 still applies. nlv: “ ”'),
            (u'MxContinuer', u'Team rules: continuer',
             u'Leave empty to use Settings.xml. Otherwise the one mark that starts a paragraph that goes '
             u'on with the open quotations, however many are open. nlv: ’'),
        ],
        'check': u'Report of Quotation marks (Mexico)',
        'desc_lead': (u'Mexico rule version of Report of Quotation marks. With this rule the text of '
                      u'poetry lines (markers q, q1, q2..., qm) counts as a level-1 quotation, so a '
                      u'quotation that starts in a poetry line with nothing else open uses the level-2 '
                      u'marks. Each such quotation is judged by its first mark, both ways are counted in '
                      u'the report (section 2b), and the ones that follow the less-used way are also '
                      u'reported in Paratext\'s results list. '),
    },
    'es': {
        'report_file': u'InformeExaminadorComillasMexico.html',
        'old_report_file': u'InformeExaminadorComillas.html',
        'old_title': u'Examinador de comillas',
        'title': u'Examinador de comillas (México)',
        'h2': u'2b. Citas en poesía (regla de México)',
        'intro': (u'Con la regla de México, el texto de las líneas de poesía (\\q, \\q1, \\q2..., \\qm...) '
                  u'cuenta como una cita de nivel 1. Una cita que empieza en una línea de poesía sin '
                  u'ninguna otra cita abierta se juzga por su primera comilla: una comilla de nivel 2 '
                  u'({l2}) indica que la poesía se toma como nivel 1, así que esta cita es de nivel 2 y '
                  u'las citas dentro de ella son de nivel 3; una comilla de nivel 1 ({l1}) indica la '
                  u'forma usual (nivel 1). No se cuentan aquí: las citas dentro de un discurso ya '
                  u'abierto, la poesía que sigue a un párrafo que empieza con un guion de diálogo (se '
                  u'toma como parte de ese discurso) ni los guiones de diálogo.'),
        'noconfig': (u'Settings.xml no indica comillas de nivel 1 y de nivel 2, así que no se pudo '
                     u'aplicar la regla de México.'),
        'same': (u'Settings.xml da las mismas comillas al nivel 1 y al nivel 2, así que no se pueden '
                 u'distinguir las dos formas.'),
        'none': u'Ninguna cita empieza en una línea de poesía sin otra cita abierta.',
        'col_book': u'Libro',
        'col_mexico': u'Comilla de nivel 2 (regla de México)',
        'col_usual': u'Comilla de nivel 1 (forma usual)',
        'total': u'Total',
        'most_mexico': (u'La mayoría de estas citas sigue la regla de México. Las {n} que empiezan con '
                        u'una comilla de nivel 1 se listan abajo y en la lista de resultados de Paratext, '
                        u'para que se puedan hacer iguales.'),
        'most_usual': (u'La mayoría de estas citas sigue la forma usual. Las {n} que empiezan con una '
                       u'comilla de nivel 2 (regla de México) se listan abajo y en la lista de resultados '
                       u'de Paratext, para que se puedan hacer iguales.'),
        'tie': (u'Las dos formas se usan igual de seguido, así que ninguna se informa en la lista de '
                u'resultados de Paratext. Elija una y haga iguales las demás.'),
        'all_mexico': u'Todas siguen la regla de México.',
        'all_usual': u'Todas siguen la forma usual.',
        'det_mexico': u'Empiezan con una comilla de nivel 2 (regla de México)',
        'det_usual': u'Empiezan con una comilla de nivel 1 (forma usual)',
        'more': u'+{0} más no mostradas.',
        'msg_usual': u'Cita en poesia empieza en nivel 1; la mayoria aqui empieza en nivel 2 (regla de Mexico)',
        'msg_mexico': u'Cita en poesia empieza en nivel 2 (regla de Mexico); la mayoria aqui empieza en nivel 1',
        'stdout': u'# {0} cita(s) en poesia no siguen la forma de la mayoria de las citas en poesia\n',
        'h2c': u'2c. Reglas de comillas del equipo (opciones de esta verificación)',
        'rules_intro': (u'Estas reglas vienen de las opciones de esta verificación y se usan en lugar de '
                        u'Settings.xml donde difieren. Las aperturas de nivel 1 que son guiones no tienen '
                        u'cierre: ese discurso termina con su párrafo, a menos que el párrafo siguiente '
                        u'empiece con el continuador. Cada cita que está directamente dentro de una cita de '
                        u'nivel 1 se compara con las comillas que corresponden a esa cita de nivel 1.'),
        'rule_l1': u'El nivel 1 abre con:',
        'rule_after': u'Dentro de un discurso con guion o de poesía, el nivel 2 usa:',
        'rule_l2mark': u'Dentro de una cita de nivel 1 con comillas, el nivel 2 usa (Settings.xml):',
        'rule_cont': u'Continuador (una sola comilla para todas las citas abiertas):',
        'kind_dash': u'Dentro de un discurso con guion',
        'kind_poetry': u'Dentro de poesía (nivel 1)',
        'kind_mark': u'Dentro de una cita de nivel 1 con comillas',
        'col_kind': u'Cita de nivel 2',
        'col_opener': u'Abre con',
        'col_count': u'Cantidad',
        'col_ok': u'¿Sigue las reglas?',
        'yes': u'sí',
        'no': u'no',
        'cont_found': u'Párrafos que continúan una cita con el continuador:',
        'bad_head': u'Comillas que no siguen estas reglas',
        'bad_open': u'abre con {0}; debería ser {1}',
        'bad_close': u'cierra con {0}; debería ser {1}',
        'bad_none': u'Todas las citas de nivel 2 siguen estas reglas.',
        'cont_settings': u'Párrafos que continúan una cita con otra comilla (el continuador de Settings.xml, \u00bb, \u201d...):',
        'bad_cont': u'continúa la cita con {0}; debería ser {1}',
        'msg_wrong_cont': u'El parrafo continua la cita con una comilla distinta de la de MxContinuer',
        'msg_open_dash': u'Dentro de un discurso con guion o de poesia esta cita debe abrir con la comilla de MxMarksAfterDashOrPoetry',
        'msg_open_mark': u'Dentro de una cita de nivel 1 con comillas esta cita debe usar las comillas de nivel 2 de Settings.xml',
        'msg_close': u'La comilla de cierre no coincide con las comillas que debe usar esta cita',
        'opt': [
            (u'MxLevel1Openers', u'Reglas del equipo: comillas de apertura de nivel 1',
             u'Déjelo vacío para usar Settings.xml. Si no, las comillas que abren una cita de nivel 1, '
             u'separadas por un espacio, guiones incluidos (un discurso con guion no tiene cierre y termina '
             u'con su párrafo, a menos que el párrafo siguiente empiece con el continuador). Náhuatl de '
             u'Orizaba (nlv): “ ― —'),
            (u'MxMarksAfterDashOrPoetry', u'Reglas del equipo: comillas de nivel 2 dentro de un guion o de poesía',
             u'Déjelo vacío para usar Settings.xml. Si no, la comilla de apertura y la de cierre, separadas '
             u'por un espacio, de una cita directamente dentro de un discurso con guion o de una línea de '
             u'poesía. Dentro de una cita de nivel 1 con comillas sigue valiendo el nivel 2 de Settings.xml. '
             u'nlv: “ ”'),
            (u'MxContinuer', u'Reglas del equipo: continuador',
             u'Déjelo vacío para usar Settings.xml. Si no, la única comilla que empieza un párrafo que '
             u'continúa las citas abiertas, sean cuantas sean. nlv: ’'),
        ],
        'check': u'Informe de comillas (México)',
        'desc_lead': (u'Versión con la regla de México del Informe de comillas. Con esta regla el texto '
                      u'de las líneas de poesía (marcadores q, q1, q2..., qm) cuenta como una cita de '
                      u'nivel 1, así que una cita que empieza en una línea de poesía sin otra cita '
                      u'abierta usa las comillas de nivel 2. Cada una de esas citas se juzga por su '
                      u'primera comilla, las dos formas se cuentan en el informe (sección 2b), y las que '
                      u'siguen la forma menos usada también se informan en la lista de resultados de '
                      u'Paratext. '),
    },
}

# ---------------------------------------------------------------------------
# Code added to the copy
# ---------------------------------------------------------------------------

STATE_BLOCK = r'''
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
        items, msg = usual, @@MSG_USUAL@@
    else:
        items, msg = mexico, @@MSG_MEXICO@@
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
    sys.stdout.write(_paratext_list_safe(@@STDOUT@@.format(len(items))))


def _mx_items_html(items, label, limit, problem):
    shown = items if limit is None else items[:limit]
    rows = u''.join(
        u'<li>{0} &mdash; <code>{1}</code></li>'.format(_ref_link(_he(ref), _goto(ref)), _he(snippet))
        for _b, _c, _r, _i, _e, ref, snippet in shown)
    if len(items) > len(shown):
        rows += u'<li>' + @@MORE@@.format(len(items) - len(shown)) + u'</li>'
    summary = u'{0} ({1})'.format(_he(label), len(items))
    if problem:
        summary = _found_html(summary, len(items))
    return u'<details><summary>{0}</summary><ul>{1}</ul></details>'.format(summary, rows)


def _mx_section_html():
    out = [u'<h2>' + @@H2@@ + u'</h2>']
    levels = _mx_levels()
    if _mx_after:
        cfg1 = _configured_by_level.get(1)
        levels = ([x for x in (cfg1['opens'] if cfg1 else []) if x != _mx_after[0]], _mx_after[:1])
    if not levels:
        out.append(u'<p><i>' + @@NOCONFIG@@ + u'</i></p>')
        return out
    l1, l2 = levels
    out.append(u'<p><i>' + _he(@@INTRO@@).replace(u'{l1}', u' '.join(_fmt_char(x) for x in l1))
               .replace(u'{l2}', u' '.join(_fmt_char(x) for x in l2)) + u'</i></p>')
    if not [x for x in l2 if x not in l1]:
        out.append(u'<p>' + @@SAME@@ + u'</p>')
        return out
    mexico, usual = _mx['mexico'], _mx['usual']
    if not mexico and not usual:
        out.append(u'<p>' + @@NONE@@ + u'</p>')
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
        @@COL_BOOK@@, @@COL_MEXICO@@, @@COL_USUAL@@))
    for b in books:
        cm_, cu_ = counts[b]['m'], counts[b]['u']
        out.append(u'<tr><td>{0}</td><td{1}>{2}</td><td{3}>{4}</td></tr>'.format(
            _he(_book_label(b)),
            u' class="warn"' if minority == 'm' and cm_ else u'', cm_,
            u' class="warn"' if minority == 'u' and cu_ else u'', cu_))
    out.append(u'<tr><th>{0}</th><th>{1}</th><th>{2}</th></tr></table>'.format(
        @@TOTAL@@, len(mexico), len(usual)))
    if not usual:
        out.append(u'<p>' + @@ALL_MEXICO@@ + u'</p>')
    elif not mexico:
        out.append(u'<p>' + @@ALL_USUAL@@ + u'</p>')
    elif minority == 'u':
        out.append(u'<p><b>' + @@MOST_MEXICO@@.replace(u'{n}', unicode(len(usual))) + u'</b></p>')
    elif minority == 'm':
        out.append(u'<p><b>' + @@MOST_USUAL@@.replace(u'{n}', unicode(len(mexico))) + u'</b></p>')
    else:
        out.append(u'<p><b>' + @@TIE@@ + u'</b></p>')
    if mexico:
        out.append(_mx_items_html(mexico, @@DET_MEXICO@@,
                                  None if minority == 'm' else _max_examples, minority == 'm'))
    if usual:
        out.append(_mx_items_html(usual, @@DET_USUAL@@,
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
        checking.outputError(i, end, @@MSG_OPEN_MARK@@ if kind == u'mark' else @@MSG_OPEN_DASH@@)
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
    checking.outputError(start, end, @@MSG_WRONG_CONT@@)
    _mx['bad'].append((u'cont', _mx['book'], ref, snippet, c, [_mx_cont]))


def _mx_check_close(i, end, c, opened, ref, snippet):
    exp = opened.get('mx_close')
    if exp and c not in exp:
        checking.outputError(i, end, @@MSG_CLOSE@@)
        _mx['bad'].append((u'close', _mx['book'], ref, snippet, c, exp))


def _mx_rules_html():
    if not _mx_options_on:
        return []
    marks = lambda xs: u' '.join(_fmt_char(x) for x in xs)
    out = [u'<h2>' + @@H2C@@ + u'</h2>', u'<p><i>' + _he(@@RULES_INTRO@@) + u'</i></p>', u'<ul>']
    cfg1 = _configured_by_level.get(1)
    cfg2 = _configured_by_level.get(2)
    if cfg1 and cfg1['opens']:
        out.append(u'<li>' + _he(@@RULE_L1@@) + u' ' + marks(cfg1['opens']) + u'</li>')
    if _mx_after:
        out.append(u'<li>' + _he(@@RULE_AFTER@@) + u' ' + marks(_mx_after) + u'</li>')
    if cfg2 and cfg2['opens']:
        out.append(u'<li>' + _he(@@RULE_L2MARK@@) + u' ' + marks(cfg2['opens'] + cfg2['closes']) + u'</li>')
    if cfg1 and cfg1['continuers']:
        out.append(u'<li>' + _he(@@RULE_CONT@@) + u' ' + marks(cfg1['continuers']) + u'</li>')
    out.append(u'</ul>')
    labels = {u'dash': @@KIND_DASH@@, u'poetry': @@KIND_POETRY@@, u'mark': @@KIND_MARK@@}
    if _mx['l2']:
        out.append(u'<table><tr><th>{0}</th><th>{1}</th><th>{2}</th><th>{3}</th></tr>'.format(
            @@COL_KIND@@, @@COL_OPENER@@, @@COL_COUNT@@, @@COL_OK@@))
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
                    @@YES@@ if ok else @@NO@@))
        out.append(u'</table>')
    if cfg1 and cfg1['continuers']:
        n = sum(_stats.get(x, {}).get('continuer_reasonable', 0) for x in cfg1['continuers'])
        out.append(u'<p>' + _he(@@CONT_FOUND@@) + u' <b>{0}</b></p>'.format(n))
        if _mx['wrong_cont']:
            out.append(u'<p>' + _he(@@CONT_SETTINGS@@) + u' <b>' +
                       _found_html(unicode(len(_mx['wrong_cont'])), len(_mx['wrong_cont'])) + u'</b></p>')
    bad = _mx['bad']
    if not bad:
        out.append(u'<p>' + _he(@@BAD_NONE@@) + u'</p>')
        return out
    out.append(u'<p><b>' + _found_html(u'{0}: {1}'.format(_he(@@BAD_HEAD@@), len(bad)), len(bad)) + u'</b></p>')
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
            fmt = {u'open': @@BAD_OPEN@@, u'close': @@BAD_CLOSE@@, u'cont': @@BAD_CONT@@}[what]
            text = fmt.format(_fmt_char(c), marks(exp))
            rows.append(u'<li>{0} &mdash; <code>{1}</code> &mdash; {2}</li>'.format(
                _ref_link(_he(ref), _goto(ref)), _he(snippet), text))
        out.append(u'<details><summary>{0}</summary><ul>{1}</ul></details>'.format(
            _found_html(u'{0}: {1}'.format(_he(_book_label(b)), len(by_book[b])), len(by_book[b])),
            u''.join(rows)))
    return out
# --- end of the Mexico rule block --------------------------------------------
'''

OPTIONS_BLOCK = r'''# --- Mexico rule: team rules as options (added by make_mexico_quotes.py) -----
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

'''


def pylit(s, ascii_only):
    body = s.replace('\\', '\\\\').replace("'", "\\'").replace('\n', '\\n')
    if ascii_only:
        body = ''.join(ch if ord(ch) < 128 else '\\u%04x' % ord(ch) for ch in body)
    return "u'" + body + "'"


def edits(t, ascii_only):
    L = lambda key: pylit(t[key], ascii_only)
    block = STATE_BLOCK
    for key, value in t.items():
        if isinstance(value, type(u'')):
            block = block.replace('@@' + key.upper() + '@@', L(key))
    assert '@@' not in block
    return [
        # 1. bisect for _mx_in_poetry.
        ('import re\n', 'import re\nimport bisect\n'),
        # 2. The Mexico rule's state and functions, after the scan state.
        ("_state = {'stack': [], 'prev_book': None, 'dash_open': None, 'dropped': []}\n",
         "_state = {'stack': [], 'prev_book': None, 'dash_open': None, 'dropped': []}\n" + block),
        # 2b. The team rules' options, before the marks are scanned.
        ("_quote_chars = frozenset(QuoteCharacters.split())\n",
         OPTIONS_BLOCK + "_quote_chars = frozenset(QuoteCharacters.split())\n"),
        ("_configured_by_level = dict((cfg['level'], cfg) for cfg in _configured_levels)\n",
         "_configured_levels = _mx_apply_options(_configured_levels)\n"
         "_configured_by_level = dict((cfg['level'], cfg) for cfg in _configured_levels)\n"),
        ("_DASH_ON_STACK = bool(_dash_open_levels)\n",
         "for _d in _mx_opt_dashes:\n    _dash_open_levels[_d] = 1\n"
         "_DASH_ON_STACK = bool(_dash_open_levels)\n"),
        ("    opens, closes = cfg['opens'], cfg['closes']\n",
         "    if dash in _mx_opt_dashes:\n        return []\n"
         "    opens, closes = cfg['opens'], cfg['closes']\n"),
        ("    matched = []\n    pos = start_pos\n",
         "    matched = []\n    pos = start_pos\n"
         "    if _mx_cont:\n"
         "        # Team rules: one continuer goes on with every open quotation.\n"
         "        live = [e for e in stack if not e.get('implicit')]\n"
         "        m = CHAR_RE.match(text, pos)\n"
         "        if live and m and m.group() == _mx_cont:\n"
         "            return [(m.group(), pos, m.end())]\n"
         "        if (live and m and m.group() in _mx['settings_cont'] and\n"
         "                not _mx_closes_in_unit(text, pos, m.group())):\n"
         "            _mx_wrong_continuer(text, pos, m.end(), m.group(), live)\n"
         "            return [(m.group(), pos, m.end())]\n"
         "        if (live and m and m.group() != _mx_cont and\n"
         "                _char_role(m.group()) == u'close'):\n"
         "            # Any other closing-type mark at a paragraph start (nlv PSA\n"
         "            # 89:30, a right guillemet): a wrong continuer too.\n"
         "            _mx_wrong_continuer(text, pos, m.end(), m.group(), live)\n"
         "            return [(m.group(), pos, m.end())]\n"
         "        return []\n"),
        ("    def ref_at(offset):\n        v = _verse_at(verse_positions, offset)\n"
         "        return u'{0} {1}:{2}'.format(book_label, chapter_label, v)\n",
         "    def ref_at(offset):\n        v = _verse_at(verse_positions, offset)\n"
         "        return u'{0} {1}:{2}'.format(book_label, chapter_label, v)\n"
         "    _mx['ref_at'] = ref_at\n"),
        ("                _record(i, end, c, 'opener_reasonable', ref, snippet)\n",
         "                _mx_after_push(i, end, c, ref, snippet)\n"
         "                _record(i, end, c, 'opener_reasonable', ref, snippet)\n"),
        ("                opened = _state['stack'].pop()\n                lvl = opened['level']\n",
         "                opened = _state['stack'].pop()\n                lvl = opened['level']\n"
         "                _mx_check_close(i, end, c, opened, ref, snippet)\n"),
        # Team rules: a poetry line is not a ContinueAt transition (nlv "p/q1
        # b/q1"): poetry inside a dash speech is part of it (nlv ACT 2:16-22,
        # Peter quotes Joel in "\\q" lines, then goes on with the continuer),
        # and the next prose paragraph decides whether the speech goes on.
        ("    transition_starts = _transition_starts(text, cm)\n",
         "    transition_starts = _transition_starts(text, cm)\n"
         "    if _mx_options_on:\n"
         "        transition_starts = set(x for x in transition_starts if not _mx_in_poetry(x))\n"),
        # A continuer with nothing open: only the first of a run is reported.
        ("\n                    _record(i, end, c, 'continuer_suspicious', ref, snippet)\n",
         "\n                    _record(i, end, c, _mx_continuer_kind(i, c), ref, snippet)\n"),
        ("\n                _record(i, end, c, 'continuer_suspicious', ref, snippet)\n",
         "\n                _record(i, end, c, _mx_continuer_kind(i, c), ref, snippet)\n"),
        # 3. Each chapter: keep the text Paratext gave (for the deferred
        #    reports) and where the poetry lines are.
        ("    text = _blank_inline(text)\n    cm = CHAPTER_RE.search(text)\n",
         "    _mx_ch = getattr(reference, 'Chapter', 0) if reference is not None else 0\n"
         "    _mx['carry'] = _mx_chapter_carry(book_num, _mx_ch)\n"
         "    _mx['raw'] = text\n"
         "    _mx['book'] = book_num\n"
         "    _mx['chapter'] = _mx_ch\n"
         "    text = _blank_inline(text)\n    cm = CHAPTER_RE.search(text)\n"
         "    _mx['text'] = text\n"
         "    _mx['poetry'] = _mx_poetry_marks(text, cm)\n"),
        # 4. A hidden entry left alone on the stack is dropped.
        ("        c = m.group()\n",
         "        c = m.group()\n"
         "        if _state['stack'] and all(e.get('implicit') for e in _state['stack']):\n"
         "            _state['stack'] = []\n"),
        # 5. The opening mark: Mexico rule or usual way.
        ("                _state['stack'].append({\n",
         "                _mx_poetry_open(i, end, c, ref, snippet)\n"
         "                _state['stack'].append({\n"),
        # 6. A closing mark never closes the hidden entry.
        ("            if _state['stack'] and not _state['stack'][-1].get('dash'):\n",
         "            if (_state['stack'] and not _state['stack'][-1].get('dash') and\n"
         "                    not _state['stack'][-1].get('implicit')):\n"),
        ("    level = dash_open.get('level')\n",
         "    if dash_open.get('implicit'):\n        return False\n"
         "    if dash_open.get('mx_closers'):\n        return c in dash_open['mx_closers']\n"
         "    level = dash_open.get('level')\n"),
        # 7. The hidden entry has no continuer.
        ("    for entry in stack:\n",
         "    for entry in [e for e in stack if not e.get('implicit')]:\n"),
        # 8. ...and is never reported as not closed.
        ("    book_label = _book_label(book_num)\n    for item in _state['stack']:\n        _unclosed.append({",
         "    book_label = _book_label(book_num)\n"
         "    _state['stack'] = [e for e in _state['stack'] if not e.get('implicit')]\n"
         "    for item in _state['stack']:\n        _unclosed.append({"),
        ("        for item in _state['stack']:\n",
         "        for item in _state['stack']:\n"
         "            if item.get('implicit'):\n                continue\n"),
        # 9. After the scan: the less-used way in Paratext's results list.
        ("checking.checkAllChapters(checkChapter)\n_flush_unclosed(_state['prev_book'])\n",
         "checking.checkAllChapters(checkChapter)\n_flush_unclosed(_state['prev_book'])\n"
         "_mx_report_minority()\n"),
        # 10. The report: section 2b, its own file name and title.
        ("    # --- Section 3: unclosed / orphan quotes",
         "    lines.extend(_mx_section_html())\n    lines.extend(_mx_rules_html())\n\n"
         "    # --- Section 3: unclosed / orphan quotes"),
        ("u'" + t['old_report_file'] + "'", L('report_file')),
        ("<title>" + t['old_title'] + " &ndash;",
         "<title>" + pylit(t['title'], ascii_only)[2:-1] + " &ndash;"),
        ("<h1>" + t['old_title'] + "</h1>", "<h1>" + pylit(t['title'], ascii_only)[2:-1] + "</h1>"),
    ]


def apply(src, changes, path):
    for old, new in changes:
        n = src.count(old)
        if n != 1:
            raise SystemExit('%s: anchor found %d times (must be once):\n%s' % (path, n, old))
        src = src.replace(old, new)
    return src


def write_text(path, text, bom=True):
    data = text.replace('\r\n', '\n').replace('\n', '\r\n')
    with io.open(path, 'w', encoding='utf-8-sig' if bom else 'utf-8', newline='') as f:
        f.write(data)


def make_py(lang, cfg):
    src = io.open(cfg['py'], encoding='utf-8-sig').read().replace('\r\n', '\n')
    out = apply(src, edits(TEXT[lang], cfg['ascii']), cfg['py'])
    header = ('# Made by CMS\\tools\\make_mexico_quotes.py from %s.\n'
              '# Do not edit: change the Quotation Examiner and rerun the script.\n'
              % os.path.relpath(cfg['py'], os.path.dirname(CMS)).replace('/', '\\'))
    first_nl = out.index('\n') + 1   # keep the coding line first
    out = out[:first_nl] + header + out[first_nl:]
    if cfg['ascii']:
        bad = [ch for ch in out if ord(ch) > 127]
        if bad:
            raise SystemExit('%s: English source is not ASCII: %r' % (cfg['name'], bad[:5]))
    write_text(os.path.join(OUT, cfg['name'] + '.py'), out)


def make_cms(lang, cfg):
    t = TEXT[lang]
    src = io.open(cfg['cms'], encoding='utf-8-sig').read().replace('\r\n', '\n')
    lines = src.split('\n')
    for idx, line in enumerate(lines):
        if line.startswith('\\check '):
            lines[idx] = '\\check ' + t['check']
        elif line.startswith('\\script '):
            lines[idx] = '\\script ' + cfg['name'] + '.py'
        elif line.startswith('\\description '):
            lines[idx] = '\\description ' + t['desc_lead'] + line[len('\\description '):]
    while lines and not lines[-1].strip():
        lines.pop()
    for name, label, desc in t['opt']:
        lines += ['', '\\optionName ' + name, '\\optionLocalizedName ' + label,
                  '\\optionDescription ' + desc, '\\optionDefault']
    write_text(os.path.join(OUT, cfg['name'] + '.cms'), '\n'.join(lines) + '\n')


# ---------------------------------------------------------------------------
# Help (.rtf): the regular help with the title, the rule, section 2b, the
# report name and how to install changed.
# ---------------------------------------------------------------------------

RTF = {
    'en': {
        'title': u'MEXICO QUOTATION EXAMINER',
        'old_title': u'QUOTATION EXAMINER',
        'rule_head': u'THE MEXICO RULE',
        'rule': [
            u'This is the Quotation Examiner with one extra rule, used by some teams in Mexico: the text '
            u'of poetry lines (\\q, \\q1, \\q2..., \\qm...) counts as a level-1 quotation. A quotation '
            u'inside poetry then starts at level 2, and a quotation inside that one is level 3.',
            u'Teams use the rule only sometimes, so the check looks at the first mark of every quotation '
            u'that starts in a poetry line with no other quotation open. A level-2 mark (for example \u201c '
            u'when level 1 is \u00ab \u00bb) means the Mexico rule; a level-1 mark means the usual way. '
            u'Quotations inside a speech that is already open are not affected: there the poetry is part '
            u'of the speech. The same goes for poetry that follows a paragraph starting with a dialogue '
            u'dash (for example a psalm quoted at the end of Jesus\'s words).',
            u'Section 2b of the report counts both ways by book. The quotations that follow the less-used '
            u'way are listed there in full and also in Paratext\'s results list, so the team can make them '
            u'the same. When both ways are used equally often, none is reported in the results list.',
        ],
        'sec2b': (u'2b.', u'Quotations in poetry (Mexico rule)',
                  u'the poetry quotations by book, Mexico rule against the usual way, with the ones that '
                  u'follow the less-used way listed in full.'),
        'install': [
            u'This check is not part of Install_Phils_tools.exe or the Phils Custom (cms) Checks plugin. '
            u'Copy mexico_quotation_examiner.cms, mexico_quotation_examiner.py, ptx_goto.py and '
            u'ParatextGoTo.exe (both from CMS\\ptx_goto; together they make the report\'s references '
            u'open in Paratext when clicked) into the cms folder of your Paratext projects folder, '
            u'for example C:\\My Paratext 9 Projects\\cms.',
            u'Restart Paratext. The check is listed as "Report of Quotation marks (Mexico)" under Phil_new '
            u'in Paratext\'s custom checks. Choose the books and options in Paratext\'s check window and '
            u'click OK.',
        ],
        'old_report': u'QuotationExaminerReport.html',
        'report': u'MexicoQuotationExaminerReport.html',
        'shared_note': (u'The first three options are the same as in the regular Report of Quotation '
                        u'marks. The last three (team rules) are only in this check.'),
        'rules_head': u'TEAM RULES (OPTIONS)',
        'rules': [
            u'Some teams have rules Settings.xml cannot hold. Orizaba Nahuatl (nlv), for example: level 1 '
            u'is a double quote, a dash or poetry; inside a dash speech or poetry, level 2 is a double '
            u'quote (inside a level-1 double quote it is Settings.xml\'s level 2, single quotes); and a '
            u'paragraph that goes on with a quotation starts with one \u2019, however many quotations '
            u'are open. The three Mx options hold such rules; left empty, Settings.xml is used.',
            u'With them set, section 2c of the report lists the rules, counts the level-2 quotations by '
            u'the level-1 quotation they are in, and lists every opening or closing mark that does not '
            u'follow the rules. Those marks are also reported in Paratext\'s results list.',
            u'With MxContinuer set, a paragraph that starts with Settings.xml\'s continuer or another '
            u'closing mark (\u00bb, \u201d) instead is reported (it still goes on with the quotation), unless that mark is closed in the same '
            u'paragraph or run of poetry lines: then it opens a new quotation. Poetry inside a dash '
            u'speech is part of the speech, which goes on when the next prose paragraph starts with the '
            u'continuer.',
            u'A speech may also start without a mark in poetry (poetry is level 1) and go on with the '
            u'continuer (MxContinuer, or Settings.xml\'s level-1 continuer when it is empty): only a '
            u'paragraph whose previous paragraph is neither poetry nor starts with the continuer is reported.',
            u'For nlv, set MxLevel1Openers to \u201c \u2015 \u2014, MxMarksAfterDashOrPoetry to '
            u'\u201c \u201d and MxContinuer to \u2019.',
        ],
        'default_word': u'Default:',
        'empty_word': u'(empty: Settings.xml)',
    },
    'es': {
        'title': u'EXAMINADOR DE COMILLAS (M\u00c9XICO)',
        'old_title': u'EXAMINADOR DE COMILLAS',
        'rule_head': u'LA REGLA DE M\u00c9XICO',
        'rule': [
            u'Este es el Examinador de comillas con una regla adicional, que usan algunos equipos en '
            u'M\u00e9xico: el texto de las l\u00edneas de poes\u00eda (\\q, \\q1, \\q2..., \\qm...) cuenta '
            u'como una cita de nivel 1. Una cita dentro de la poes\u00eda empieza entonces en el nivel 2, '
            u'y una cita dentro de esa es de nivel 3.',
            u'Los equipos usan la regla solo a veces, as\u00ed que la verificaci\u00f3n mira la primera '
            u'comilla de cada cita que empieza en una l\u00ednea de poes\u00eda sin ninguna otra cita '
            u'abierta. Una comilla de nivel 2 (por ejemplo \u201c cuando el nivel 1 es \u00ab \u00bb) '
            u'indica la regla de M\u00e9xico; una comilla de nivel 1 indica la forma usual. Las citas '
            u'dentro de un discurso ya abierto no cambian: all\u00ed la poes\u00eda es parte del discurso. '
            u'Lo mismo vale para la poes\u00eda que sigue a un p\u00e1rrafo que empieza con un guion de '
            u'di\u00e1logo (por ejemplo un salmo citado al final de las palabras de Jes\u00fas).',
            u'La secci\u00f3n 2b del informe cuenta las dos formas por libro. Las citas que siguen la forma '
            u'menos usada se listan all\u00ed completas y tambi\u00e9n en la lista de resultados de Paratext, '
            u'para que el equipo las pueda hacer iguales. Cuando las dos formas se usan igual de seguido, '
            u'ninguna se informa en la lista de resultados.',
        ],
        'sec2b': (u'2b.', u'Citas en poes\u00eda (regla de M\u00e9xico)',
                  u'las citas en poes\u00eda por libro, la regla de M\u00e9xico frente a la forma usual, con '
                  u'las que siguen la forma menos usada listadas completas.'),
        'install': [
            u'Esta verificaci\u00f3n no forma parte de Install_Phils_tools.exe ni del complemento '
            u'Verificaciones personalizadas (cms) de Phil. Copie mexico_quotation_examiner_sp.cms, '
            u'mexico_quotation_examiner_sp.py, ptx_goto.py y ParatextGoTo.exe (los dos de CMS\\ptx_goto; '
            u'juntos hacen que las referencias del informe se abran en Paratext al pulsarlas) a la carpeta cms de su carpeta de proyectos de Paratext, por ejemplo '
            u'C:\\My Paratext 9 Projects\\cms.',
            u'Reinicie Paratext. La verificaci\u00f3n aparece como \u00abInforme de comillas (M\u00e9xico)\u00bb '
            u'en Herramientas_Espa\u00f1ol, entre las verificaciones personalizadas de Paratext. Elija los '
            u'libros y las opciones en la ventana de verificaci\u00f3n de Paratext y haga clic en Aceptar.',
        ],
        'old_report': u'InformeExaminadorComillas.html',
        'report': u'InformeExaminadorComillasMexico.html',
        'shared_note': (u'Las tres primeras opciones son las mismas que las del Informe de comillas '
                        u'normal. Las tres últimas (reglas del equipo) solo están en esta verificación.'),
        'rules_head': u'REGLAS DEL EQUIPO (OPCIONES)',
        'rules': [
            u'Algunos equipos tienen reglas que Settings.xml no puede guardar. Por ejemplo, el náhuatl de '
            u'Orizaba (nlv): el nivel 1 es una comilla doble, un guion o la poesía; dentro de un discurso '
            u'con guion o de poesía, el nivel 2 es una comilla doble (dentro de una comilla doble de '
            u'nivel 1 es el nivel 2 de Settings.xml, comillas simples); y un párrafo que continúa una '
            u'cita empieza con una sola \u2019, sean cuantas sean las citas abiertas. Las tres opciones '
            u'Mx guardan esas reglas; vacías, se usa Settings.xml.',
            u'Con ellas, la sección 2c del informe muestra las reglas, cuenta las citas de nivel 2 según '
            u'la cita de nivel 1 en que están y lista cada comilla de apertura o de cierre que no sigue '
            u'las reglas. Esas comillas también se informan en la lista de resultados de Paratext.',
            u'Con MxContinuer, se informa un párrafo que empieza en cambio con la comilla de '
            u'continuación de Settings.xml u otra comilla de cierre (\u00bb, \u201d) (la cita sigue igual), salvo que esa comilla se cierre en el '
            u'mismo párrafo o en las mismas líneas de poesía: entonces abre una cita nueva. La poesía '
            u'dentro de un discurso con guion es parte del discurso, que sigue cuando el siguiente '
            u'párrafo en prosa empieza con la comilla de continuación.',
            u'Un discurso también puede empezar sin comilla en poesía (la poesía es nivel 1) y seguir con la '
            u'comilla de continuación (MxContinuer, o la de nivel 1 de Settings.xml si está vacía): solo se '
            u'informa un párrafo cuyo párrafo anterior no es poesía ni empieza con la comilla de continuación.',
            u'Para nlv, ponga MxLevel1Openers en \u201c \u2015 \u2014, MxMarksAfterDashOrPoetry en '
            u'\u201c \u201d y MxContinuer en \u2019.',
        ],
        'default_word': u'Predeterminado:',
        'empty_word': u'(vacío: Settings.xml)',
    },
}


def rtf_esc(s):
    out = []
    for ch in s:
        o = ord(ch)
        if ch in '\\{}':
            out.append('\\' + ch)
        elif o < 128:
            out.append(ch)
        else:
            try:
                b = ch.encode('cp1252')
                out.append("\\'%02x" % b[0])
            except UnicodeEncodeError:
                out.append('\\u%d?' % (o if o < 32768 else o - 65536))
    return ''.join(out)


def make_rtf(lang, cfg):
    r = RTF[lang]
    src = io.open(cfg['rtf'], encoding='cp1252').read().replace('\r\n', '\n')
    lines = src.split('\n')
    title_line = '\\pard\\sb0\\sa240\\qc\\b\\f0\\fs32\\cf1 ' + rtf_esc(r['old_title']) + '\\par'
    if lines.count(title_line) != 1:
        raise SystemExit('%s: title line not found' % cfg['rtf'])
    lines[lines.index(title_line)] = title_line.replace(rtf_esc(r['old_title']), rtf_esc(r['title']))
    # The rule, before the first section heading after PURPOSE.
    heads = [i for i, l in enumerate(lines) if l.startswith('\\pard\\sb240\\sa80\\keepn\\b\\f0\\fs22\\cf2 ')]
    if len(heads) < 3:
        raise SystemExit('%s: section headings not found' % cfg['rtf'])
    rule = ['\\pard\\sb240\\sa80\\keepn\\b\\f0\\fs22\\cf2 ' + rtf_esc(r['rule_head']) + '\\par']
    rule += ['\\pard\\sb0\\sa120\\b0\\f0\\fs20\\cf0 ' + rtf_esc(p) + '\\par' for p in r['rule']]
    lines[heads[0]:heads[0]] = rule
    # Section 2b after the report's item 2.
    item2 = [i for i, l in enumerate(lines) if l.startswith('\\pard\\li720\\fi-360\\sb0\\sa80\\f0\\fs20 2.\\tab')]
    # The first is the report's item 2, the second "How to use" step 2.
    if len(item2) != 2:
        raise SystemExit('%s: report item 2 not found' % cfg['rtf'])
    num, name, what = r['sec2b']
    lines.insert(item2[0] + 1, '\\pard\\li720\\fi-360\\sb0\\sa80\\f0\\fs20 ' + num + '\\tab{\\b ' +
                 rtf_esc(name) + '}\\emdash ' + rtf_esc(what) + '\\par')
    # How to use: steps 1 and 2 (the plugin) become the copy steps.
    s1 = [i for i, l in enumerate(lines) if l.startswith('\\pard\\li720\\fi-360\\sb0\\sa80\\b0\\f0\\fs20 1.\\tab')]
    s2 = [i for i, l in enumerate(lines) if l.startswith('\\pard\\li720\\fi-360\\sb0\\sa80\\f0\\fs20 2.\\tab')]
    s2 = [i for i in s2 if s1 and i == s1[-1] + 1]
    if len(s1) != 2 or len(s2) != 1:
        raise SystemExit('%s: how-to-use steps not found' % cfg['rtf'])
    lines[s1[-1]] = '\\pard\\li720\\fi-360\\sb0\\sa80\\b0\\f0\\fs20 1.\\tab ' + rtf_esc(r['install'][0]) + '\\par'
    lines[s2[0]] = '\\pard\\li720\\fi-360\\sb0\\sa80\\f0\\fs20 2.\\tab ' + rtf_esc(r['install'][1]) + '\\par'
    text = '\n'.join(lines)
    if text.count(r['old_report']) != 1:
        raise SystemExit('%s: report name found %d times' % (cfg['rtf'], text.count(r['old_report'])))
    text = text.replace(r['old_report'], r['report'])
    # A note on the options, after the OPTIONS heading.
    opt = [i for i, l in enumerate(text.split('\n')) if l.startswith('\\pard\\sb240\\sa80\\keepn\\b\\f0\\fs22\\cf2 ')]
    lines = text.split('\n')
    lines.insert(opt[-1] + 1, '\\pard\\sb0\\sa120\\b0\\f0\\fs20\\cf0 ' + rtf_esc(r['shared_note']) + '\\par')
    # Team rules: a section before OPTIONS, and the three options at the end.
    opt = [i for i, l in enumerate(lines) if l.startswith('\\pard\\sb240\\sa80\\keepn\\b\\f0\\fs22\\cf2 ')]
    rules = ['\\pard\\sb240\\sa80\\keepn\\b\\f0\\fs22\\cf2 ' + rtf_esc(r['rules_head']) + '\\par']
    rules += ['\\pard\\sb0\\sa120\\b0\\f0\\fs20\\cf0 ' + rtf_esc(x) + '\\par' for x in r['rules']]
    lines[opt[-1]:opt[-1]] = rules
    while lines and not lines[-1].strip():
        lines.pop()
    if lines[-1].strip() != '}':
        raise SystemExit('%s: no closing brace at the end' % cfg['rtf'])
    extra = []
    for name, label, desc in TEXT[lang]['opt']:
        extra.append('\\pard\\li360\\sb160\\sa0\\keepn\\b\\f1\\fs20\\cf3 ' + name + '\\par')
        extra.append('\\pard\\li720\\sb60\\sa0\\b0\\f0\\fs20{\\b ' + rtf_esc(r['default_word']) +
                     '}  {\\i ' + rtf_esc(r['empty_word']) + '}\\par')
        extra.append('\\pard\\li720\\sb40\\sa80\\f0\\fs20 ' + rtf_esc(desc) + '\\par')
    lines[-1:-1] = extra
    data = '\n'.join(lines).replace('\n', '\r\n')
    with io.open(os.path.join(OUT, cfg['name'] + '.rtf'), 'w', encoding='cp1252', newline='') as f:
        f.write(data)


def main():
    if not os.path.isdir(OUT):
        os.makedirs(OUT)
    for lang, cfg in sorted(LANGS.items()):
        make_py(lang, cfg)
        make_cms(lang, cfg)
        make_rtf(lang, cfg)
        print('%s: %s.py/.cms/.rtf' % (lang, cfg['name']))
    print('written to %s' % OUT)


if __name__ == '__main__':
    main()

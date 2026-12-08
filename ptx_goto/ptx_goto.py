# -*- coding: utf-8 -*-
# Shared by the CMS "Report of ..." checks: makes the references in their HTML
# reports clickable. A "ptxgoto:MAT.1.5" link runs ParatextGoTo.exe, which
# sends the reference to Paratext through SantaFe focus sharing (Paratext
# follows it when the text window's scroll group follows other programs).
#
# Deploy this file and ParatextGoTo.exe into the cms folder beside the
# checks. A check imports it inside try/except, so without this file its
# report keeps plain-text references.
import os
import re

_EXE = u'ParatextGoTo.exe'
_REF_RE = re.compile(r'^\s*([A-Z0-9]{3}) +(\d+):(\d+|-)', re.UNICODE)
_BOOK_RE = re.compile(r'^\s*([A-Z0-9]{3})\s*$', re.UNICODE)

_enabled = None   # cached result of enabled(); None = not checked yet


def _to_unicode(s):
    if s is None:
        return u''
    if isinstance(s, bytes):
        try:
            return s.decode('utf-8')
        except UnicodeDecodeError:
            return s.decode('mbcs', 'replace')
    return s


def _exists(path):
    try:
        return os.path.isfile(path.encode('mbcs') if isinstance(path, type(u'')) else path)
    except Exception:
        return False


def _find_exe(project_dir):
    dirs = []
    try:
        dirs.append(os.path.dirname(os.path.abspath(__file__)))
    except NameError:
        pass
    if project_dir:
        dirs.append(os.path.normpath(os.path.join(_to_unicode(project_dir), u'..', u'cms')))
    for d in dirs:
        p = os.path.join(_to_unicode(d), _EXE)
        if _exists(p):
            return p
    return None


def _set_reg_value(winreg, key_path, name, value):
    key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path)
    try:
        try:
            current = winreg.QueryValueEx(key, name)[0]
        except WindowsError:
            current = None
        if current != value:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
    finally:
        winreg.CloseKey(key)


def enabled(project_dir=None):
    """True when ParatextGoTo.exe was found and the ptxgoto: link type is
    registered for the current user (HKCU, no admin rights). Checked once
    per process."""
    global _enabled
    if _enabled is None:
        _enabled = False
        try:
            exe = _find_exe(project_dir)
            if exe:
                import _winreg as winreg
                base = u'Software' + os.sep + u'Classes' + os.sep + u'ptxgoto'
                _set_reg_value(winreg, base, u'', u'URL:Paratext go to')
                _set_reg_value(winreg, base, u'URL Protocol', u'')
                command = os.sep.join([base, u'shell', u'open', u'command'])
                _set_reg_value(winreg, command, u'', u'"{0}" "%1"'.format(exe))
                _enabled = True
        except Exception:
            _enabled = False
    return _enabled


def target(ref):
    """'GEN 1:5', 'GEN 1:5-6' or 'GEN 1:5,6' -> 'GEN.1.5' (first verse);
    a verse of '-' (text before the first verse) -> verse 0. Anything else
    (no chapter, '?', 'Book 3') -> None."""
    m = _REF_RE.match(_to_unicode(ref))
    if not m:
        return None
    verse = m.group(3)
    if verse == u'-':
        verse = u'0'
    return u'{0}.{1}.{2}'.format(m.group(1), int(m.group(2)), int(verse))


def book_target(code):
    """'GEN' -> 'GEN.1.0', the book's header (for per-book report rows)."""
    m = _BOOK_RE.match(_to_unicode(code))
    if not m:
        return None
    return m.group(1) + u'.1.0'


def link(inner_html, tgt):
    """Wraps already-escaped HTML in a ptxgoto: link; returns it unchanged
    when tgt is None or links are not enabled. target="_top" makes the click
    also work inside All Reports' iframes."""
    if not tgt or not _enabled:
        return inner_html
    return (u'<a class="ptxgoto" href="ptxgoto:{0}" target="_top" '
            u'style="color:inherit">{1}</a>').format(tgt, inner_html)


def hint_html(spanish=False):
    # The second sentence says what was registered and how to remove it, since the
    # registration happens without asking. spanish: True = Spanish, 'fr' = French.
    if spanish == 'fr':
        text = (u'Cliquez sur une r\u00e9f\u00e9rence pour y aller dans Paratext (le groupe '
                u'de d\u00e9filement de la fen\u00eatre doit suivre les autres programmes). Pour '
                u'cela, le type de lien \u00ab\u00a0ptxgoto:\u00a0\u00bb est enregistr\u00e9 pour '
                u'votre compte Windows\u00a0; pour le retirer, ex\u00e9cutez '
                u'ParatextGoTo.exe --unregister depuis le dossier cms.')
    elif spanish:
        text = (u'Haga clic en una referencia para ir a ella en Paratext (el grupo de '
                u'desplazamiento de la ventana debe seguir a otros programas). Para esto se '
                u'registra el tipo de enlace "ptxgoto:" en su cuenta de Windows; para quitarlo, '
                u'ejecute ParatextGoTo.exe --unregister desde la carpeta cms.')
    else:
        text = (u"Click a reference to go there in Paratext (its window's "
                u'scroll group must follow other programs). For this, the "ptxgoto:" link '
                u'type is registered for your Windows account; to remove it, run '
                u'ParatextGoTo.exe --unregister from the cms folder.')
    return u'<p class="ptxgoto-hint">' + text + u'</p>'


# ---------------------------------------------------------------------------
# Sortable tables. A report puts sort_hint(lang) above its table and
# sort_script(lang) just before </body>. The script makes every table whose
# first row is all <th> sortable by a click on a column title (again =
# reversed), without changing how the rows are written: keys come from the
# cell text (a reference like "GEN 1:5" or a book code sorts in canonical
# book order, numbers as numbers, text ignoring case and accents) or from a
# data-sort attribute. Empty cells, "empty"/"missing" cells and a lone dash
# always sort last, except in a column holding one value only (check marks),
# where the first click puts the filled cells first. Equal keys keep the
# order the report wrote. Tables with merged cells or class "nosort" are
# left alone. lang: 'en', 'es' or 'fr' (True = Spanish, as in hint_html).
# Project Checker's report_extract.py strips both pieces when comparing.
# ---------------------------------------------------------------------------

_SORT_TEXT = {
    'en': (u'Click a column title to sort the table by that column; click it '
           u'again to reverse the order.', u'Click to sort'),
    'es': (u'Haga clic en el t\u00edtulo de una columna para ordenar la tabla por esa '
           u'columna; otro clic invierte el orden.', u'Haga clic para ordenar'),
    'fr': (u'Cliquez sur le titre d\u2019une colonne pour trier le tableau selon cette '
           u'colonne\u00a0; cliquez de nouveau pour inverser l\u2019ordre.', u'Cliquez pour trier'),
}

# Paratext's book order (SIL.Scripture's canon, 123 books).
_SORT_BOOKS = (u' GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB '
               u'PSA PRO ECC SNG ISA JER LAM EZK DAN HOS JOL AMO OBA JON MIC NAM HAB ZEP '
               u'HAG ZEC MAL MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP COL 1TH 2TH 1TI '
               u'2TI TIT PHM HEB JAS 1PE 2PE 1JN 2JN 3JN JUD REV TOB JDT ESG WIS SIR BAR '
               u'LJE S3Y SUS BEL 1MA 2MA 3MA 4MA 1ES 2ES MAN PS2 ODA PSS JSA JDB TBS SST '
               u'DNT BLT XXA XXB XXC XXD XXE XXF XXG FRT BAK OTH 3ES EZA 5EZ 6EZ INT CNC '
               u'GLO TDX NDX DAG PS3 2BA LBA JUB ENO 1MQ 2MQ 3MQ REP 4BA LAO ')

_SORT_JS = ur'''<script id="sortable-tables">
(function () {
  var BOOKS = '%BOOKS%', TIP = '%TIP%';
  var refRe = /^([A-Z0-9]{3}) +(\d+):(\d+)/, bookRe = /^([A-Z0-9]{3})$/;
  var numRe = /^-?\d+(?:[.,]\d+)?$/, blankRe = /(^| )(empty|missing)( |$)/;
  function bookNo(code) { return BOOKS.indexOf(' ' + code + ' '); }
  function textOf(el) {
    return (el.textContent || el.innerText || '').replace(/\s+/g, ' ').replace(/^ | $/g, '');
  }
  function isBlank(cell, t) {
    if (t === '' || t === '\u2014' || t === '\u2013' || blankRe.test(cell.className)) { return true; }
    var kids = cell.children;
    return !!kids && kids.length === 1 && blankRe.test(kids[0].className) && textOf(kids[0]) === t;
  }
  function keyOf(cell) {
    if (!cell) { return null; }
    var t = cell.getAttribute('data-sort'), m, b;
    if (t === null) {
      t = textOf(cell);
      if (isBlank(cell, t)) { return null; }
    }
    if (t === '') { return null; }
    if ((m = refRe.exec(t)) && (b = bookNo(m[1])) >= 0) { return {g: 0, n: [b, +m[2], +m[3]], t: t}; }
    if ((m = bookRe.exec(t)) && (b = bookNo(m[1])) >= 0) { return {g: 0, n: [b, 0, 0], t: t}; }
    if (numRe.test(t)) { return {g: 1, n: [parseFloat(t.replace(',', '.'))], t: t}; }
    return {g: 2, t: t};
  }
  function compare(x, y) {
    if (x.g !== y.g) { return x.g - y.g; }
    if (x.g < 2) {
      for (var i = 0; i < x.n.length; i++) {
        if (x.n[i] !== y.n[i]) { return x.n[i] < y.n[i] ? -1 : 1; }
      }
      return 0;
    }
    return x.t.localeCompare(y.t, undefined, {sensitivity: 'base', numeric: true});
  }
  function setup(table) {
    if (/(^| )nosort( |$)/.test(table.className)) { return; }
    var all = table.rows, head = all[0], body = [], i, j, r;
    if (!head || all.length < 3) { return; }
    for (j = 0; j < head.cells.length; j++) {
      if (head.cells[j].tagName !== 'TH' || head.cells[j].colSpan > 1) { return; }
    }
    for (i = 1; i < all.length; i++) {
      r = all[i];
      if (r.cells.length !== head.cells.length || r.parentNode !== all[1].parentNode) { return; }
      for (j = 0; j < r.cells.length; j++) {
        if (r.cells[j].tagName !== 'TD' || r.cells[j].colSpan > 1 || r.cells[j].rowSpan > 1) { return; }
      }
      r.sortIndex = i;
      body.push(r);
    }
    var current = -1, dir = 1, parent = body[0].parentNode;
    function sortBy(c) {
      var flag = true, seen = null, k, n;
      for (n = 0; n < body.length; n++) {
        k = keyOf(body[n].cells[c]);
        body[n].sortKey = k;
        if (k) {
          if (seen === null) { seen = k.t; } else if (seen !== k.t) { flag = false; }
        }
      }
      if (seen === null) { flag = false; }
      dir = c === current ? -dir : (flag ? -1 : 1);
      current = c;
      body.sort(function (a, b) {
        var x = a.sortKey, y = b.sortKey, res = 0;
        if (!x || !y) {
          if (x || y) { res = flag ? dir * (x ? 1 : -1) : (x ? -1 : 1); }
        } else {
          res = dir * compare(x, y);
        }
        return res || a.sortIndex - b.sortIndex;
      });
      for (n = 0; n < body.length; n++) { parent.appendChild(body[n]); }
      for (n = 0; n < head.cells.length; n++) {
        head.cells[n].className = head.cells[n].className.replace(/ ?sort-(asc|desc)/g, '');
      }
      head.cells[c].className += dir === 1 ? ' sort-asc' : ' sort-desc';
    }
    function hook(c) {
      var th = head.cells[c];
      th.className += ' sortable';
      if (!th.title) { th.title = TIP; }
      th.onclick = function () { sortBy(c); };
    }
    for (j = 0; j < head.cells.length; j++) { hook(j); }
  }
  var style = document.createElement('style');
  style.appendChild(document.createTextNode(
    'th.sortable{cursor:pointer}th.sortable:hover{text-decoration:underline}' +
    'th.sort-asc:after{content:" \u25b2";font-size:9px}th.sort-desc:after{content:" \u25bc";font-size:9px}'));
  (document.head || document.getElementsByTagName('head')[0] || document.body).appendChild(style);
  var tables = document.getElementsByTagName('table'), list = [], t;
  for (t = 0; t < tables.length; t++) { list.push(tables[t]); }
  for (t = 0; t < list.length; t++) { setup(list[t]); }
})();
</script>
'''


def _sort_lang(lang):
    if lang is True or lang in ('es', u'es'):
        return 'es'
    if lang in ('fr', u'fr'):
        return 'fr'
    return 'en'


def sort_hint(lang='en'):
    """The line telling the reader that the table can be sorted."""
    return u'<p class="sort-hint">' + _SORT_TEXT[_sort_lang(lang)][0] + u'</p>'


def sort_script(lang='en'):
    """The script that makes the page's tables sortable, ending with a
    newline, for just before </body>."""
    return (_SORT_JS.replace(u'%BOOKS%', _SORT_BOOKS)
            .replace(u'%TIP%', _SORT_TEXT[_sort_lang(lang)][1]))

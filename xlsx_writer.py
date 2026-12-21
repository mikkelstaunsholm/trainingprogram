"""Minimal .xlsx writer using only the Python standard library."""
import datetime
import zipfile
from xml.sax.saxutils import escape

NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main'
RNS = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships'
EPOCH = datetime.date(1899, 12, 30)
NUMFMT = {'date': (164, 'ddd d mmm yyyy'), 'int': (1, None), 'pct': (9, None), 'dec1': (165, '0.0'), 'dec2': (2, None)}


class F:
    """A formula with a cached value so viewers that do not recalculate still show a result."""

    def __init__(self, formula, value):
        self.f = formula.lstrip('=')
        self.v = value


def col_letter(c):
    s = ''
    while c:
        c, r = divmod(c - 1, 26)
        s = chr(65 + r) + s
    return s


def ref(r, c, absolute=False):
    return f'${col_letter(c)}${r}' if absolute else f'{col_letter(c)}{r}'


class Sheet:
    def __init__(self, name):
        self.name = name
        self.cells = {}
        self.widths = {}
        self.heights = {}
        self.freeze = None
        self.autofilter = None
        self.merges = []
        self.cond = []

    def set(self, r, c, value, style=0):
        self.cells[(r, c)] = (value, style)

    def row(self, r, values, style=0, start=1):
        for i, v in enumerate(values):
            if v is not None:
                self.set(r, start + i, v, style[i] if isinstance(style, (list, tuple)) else style)

    def qname(self):
        return f"'{self.name}'" if ' ' in self.name else self.name


class Workbook:
    def __init__(self):
        self.sheets = []
        self.fonts = [(False, False, 11, '000000')]
        self.fills = []
        self.xfs = [(0, 0, 0, 0, None, None, False)]
        self._cache = {}

    def sheet(self, name):
        s = Sheet(name)
        self.sheets.append(s)
        return s

    def style(self, bold=False, italic=False, size=11, color='000000', fill=None, wrap=False,
              h=None, v='top', fmt=None, border=True):
        key = (bold, italic, size, color, fill, wrap, h, v, fmt, border)
        if key in self._cache:
            return self._cache[key]
        font = (bold, italic, size, color)
        if font not in self.fonts:
            self.fonts.append(font)
        fill_id = 0
        if fill:
            if fill not in self.fills:
                self.fills.append(fill)
            fill_id = self.fills.index(fill) + 2
        xf = (NUMFMT[fmt][0] if fmt else 0, self.fonts.index(font), fill_id, 1 if border else 0, h, v, wrap)
        self.xfs.append(xf)
        self._cache[key] = len(self.xfs) - 1
        return self._cache[key]

    def _styles_xml(self):
        x = [f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="{NS}">']
        custom = [(i, code) for i, code in NUMFMT.values() if code]
        x.append(f'<numFmts count="{len(custom)}">' + ''.join(
            f'<numFmt numFmtId="{i}" formatCode="{escape(code)}"/>' for i, code in custom) + '</numFmts>')
        x.append(f'<fonts count="{len(self.fonts)}">')
        for b, i, sz, col in self.fonts:
            x.append('<font>' + ('<b/>' if b else '') + ('<i/>' if i else '') +
                     f'<sz val="{sz}"/><color rgb="FF{col}"/><name val="Calibri"/><family val="2"/></font>')
        x.append('</fonts>')
        x.append(f'<fills count="{len(self.fills) + 2}"><fill><patternFill patternType="none"/></fill>'
                 '<fill><patternFill patternType="gray125"/></fill>')
        for f in self.fills:
            x.append(f'<fill><patternFill patternType="solid"><fgColor rgb="FF{f}"/><bgColor indexed="64"/></patternFill></fill>')
        x.append('</fills>')
        side = ''.join(f'<{s} style="thin"><color rgb="FFBFBFBF"/></{s}>' for s in ('left', 'right', 'top', 'bottom'))
        x.append('<borders count="2"><border><left/><right/><top/><bottom/><diagonal/></border>'
                 f'<border>{side}<diagonal/></border></borders>')
        x.append('<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>')
        x.append(f'<cellXfs count="{len(self.xfs)}">')
        for nf, fo, fi, bo, h, v, wrap in self.xfs:
            al = ''
            if h or v or wrap:
                al = '<alignment' + (f' horizontal="{h}"' if h else '') + (f' vertical="{v}"' if v else '') + \
                     (' wrapText="1"' if wrap else '') + '/>'
            x.append(f'<xf numFmtId="{nf}" fontId="{fo}" fillId="{fi}" borderId="{bo}" xfId="0" applyNumberFormat="1" '
                     f'applyFont="1" applyFill="1" applyBorder="1" applyAlignment="1">{al}</xf>')
        x.append('</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles>')
        x.append('<dxfs count="1"><dxf><font><b/></font><fill><patternFill><bgColor rgb="FFFFFF66"/></patternFill></fill></dxf></dxfs>')
        x.append('</styleSheet>')
        return ''.join(x)

    @staticmethod
    def _cell_xml(r, c, value, style):
        a = f'r="{ref(r, c)}" s="{style}"'
        if isinstance(value, F):
            f = escape(value.f)
            if isinstance(value.v, str):
                return f'<c {a} t="str"><f>{f}</f><v>{escape(value.v)}</v></c>'
            return f'<c {a}><f>{f}</f><v>{value.v}</v></c>'
        if value is None or value == '':
            return f'<c {a}/>'
        if isinstance(value, datetime.date):
            return f'<c {a}><v>{(value - EPOCH).days}</v></c>'
        if isinstance(value, (int, float)):
            return f'<c {a}><v>{value}</v></c>'
        text = escape(str(value)).replace('\n', '&#10;')
        return f'<c {a} t="inlineStr"><is><t xml:space="preserve">{text}</t></is></c>'

    def _sheet_xml(self, s):
        x = [f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="{NS}">']
        if s.freeze:
            fr, fc = s.freeze
            attrs = (f' xSplit="{fc - 1}"' if fc > 1 else '') + (f' ySplit="{fr - 1}"' if fr > 1 else '')
            pane = 'bottomRight' if fr > 1 and fc > 1 else ('bottomLeft' if fr > 1 else 'topRight')
            x.append(f'<sheetViews><sheetView workbookViewId="0"><pane{attrs} topLeftCell="{ref(fr, fc)}" '
                     f'activePane="{pane}" state="frozen"/></sheetView></sheetViews>')
        else:
            x.append('<sheetViews><sheetView workbookViewId="0"/></sheetViews>')
        x.append('<sheetFormatPr defaultRowHeight="15"/>')
        if s.widths:
            x.append('<cols>' + ''.join(f'<col min="{c}" max="{c}" width="{w}" customWidth="1"/>'
                                        for c, w in sorted(s.widths.items())) + '</cols>')
        x.append('<sheetData>')
        rows = {}
        for (r, c), cell in s.cells.items():
            rows.setdefault(r, {})[c] = cell
        for r in sorted(rows):
            ht = f' ht="{s.heights[r]}" customHeight="1"' if r in s.heights else ''
            x.append(f'<row r="{r}"{ht}>' + ''.join(self._cell_xml(r, c, *rows[r][c]) for c in sorted(rows[r])) + '</row>')
        x.append('</sheetData>')
        if s.autofilter:
            x.append(f'<autoFilter ref="{s.autofilter}"/>')
        if s.merges:
            x.append(f'<mergeCells count="{len(s.merges)}">' + ''.join(f'<mergeCell ref="{m}"/>' for m in s.merges) + '</mergeCells>')
        for i, (rng, formula) in enumerate(s.cond):
            x.append(f'<conditionalFormatting sqref="{rng}"><cfRule type="expression" dxfId="0" priority="{i + 1}">'
                     f'<formula>{escape(formula)}</formula></cfRule></conditionalFormatting>')
        x.append('<pageMargins left="0.5" right="0.5" top="0.5" bottom="0.5" header="0.3" footer="0.3"/>')
        x.append('<pageSetup orientation="landscape"/>')
        x.append('</worksheet>')
        return ''.join(x)

    def save(self, path):
        n = len(self.sheets)
        ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
              '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
              '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
              '<Default Extension="xml" ContentType="application/xml"/>'
              '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
              '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
              + ''.join(f'<Override PartName="/xl/worksheets/sheet{i + 1}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' for i in range(n))
              + '</Types>')
        rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                '</Relationships>')
        wb = [f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="{NS}" xmlns:r="{RNS}">'
              '<bookViews><workbookView xWindow="0" yWindow="0" windowWidth="28800" windowHeight="16000" activeTab="0"/></bookViews><sheets>']
        wb += [f'<sheet name="{escape(s.name)}" sheetId="{i + 1}" r:id="rId{i + 1}"/>' for i, s in enumerate(self.sheets)]
        wb.append('</sheets>')
        filt = [(i, s) for i, s in enumerate(self.sheets) if s.autofilter]
        if filt:
            wb.append('<definedNames>' + ''.join(
                f'<definedName name="_xlnm._FilterDatabase" localSheetId="{i}" hidden="1">{escape(s.qname())}!'
                + ':'.join('$' + ''.join(ch for ch in p if ch.isalpha()) + '$' + ''.join(ch for ch in p if ch.isdigit())
                           for p in s.autofilter.split(':')) + '</definedName>' for i, s in filt) + '</definedNames>')
        wb.append('<calcPr calcId="191029" fullCalcOnLoad="1"/></workbook>')
        wrels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                 '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 + ''.join(f'<Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{i + 1}.xml"/>' for i in range(n))
                 + f'<Relationship Id="rId{n + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/>'
                 '</Relationships>')
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as z:
            z.writestr('[Content_Types].xml', ct)
            z.writestr('_rels/.rels', rels)
            z.writestr('xl/workbook.xml', ''.join(wb))
            z.writestr('xl/_rels/workbook.xml.rels', wrels)
            z.writestr('xl/styles.xml', self._styles_xml())
            for i, s in enumerate(self.sheets):
                z.writestr(f'xl/worksheets/sheet{i + 1}.xml', self._sheet_xml(s))

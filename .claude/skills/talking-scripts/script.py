"""Turn scripts written as plain text into one document each, ready for Google Drive, and into rows for the topics sheet.

    python -X utf8 .claude/skills/talking-scripts/script.py <folder of .txt scripts> <folder for the documents> [trends.json]

SKILL.md shows how a script is written. It stops at the first script with a mistake in it, and says what is wrong.
"""
import csv
import json
import re
import sys
from pathlib import Path

LENGTHS = ('short', 'long')
SHORTS = 'Lines for the Shorts'  # the last part of a long script: only what the Shorts cut from it need as well
NEEDED = ('category', 'length', 'search', 'from', 'post', 'checked')
SCORES = ('5: original or official source, plus a second one. 4: original or official source. 3: second-hand, an estimate, '
          'or a small or narrow study. 2 or 1: do not film.')
SHEET = ['Topic', 'Script', 'Category', 'Length', 'Time', 'How trendy', 'Searches: last 4 weeks against the year',
         'News stories, 30 days', 'Where the idea is from', 'Best time to post', 'Confidence out of 5',
         'Check again before filming', 'Checked on', 'Status']


def split(line, most):
    return [part.strip() for part in line.split(' | ', most - 1)]


def read(text):
    """A script as a dict. A mistake in it is a ValueError that says where."""
    head, *parts = re.split(r'^--- *(\w+) *$', text.strip(), flags=re.M)
    lines = head.strip().splitlines()
    if not lines[0].startswith('# '):
        raise ValueError('the first line has to be "# Title"')
    script = {'title': lines[0][2:].strip(), 'again': '', 'say': [], 'facts': [], 'notes': []}
    for line in lines[1:]:
        if line.strip():
            key, _, value = line.partition(':')
            script[key.strip()] = value.strip()
    missing = [key for key in NEEDED if not script.get(key)]
    if missing:
        raise ValueError('nothing for ' + ', '.join(missing))
    if script['length'] not in LENGTHS:
        raise ValueError('length has to be short or long')
    for name, body in zip(parts[::2], parts[1::2]):
        for line in filter(None, (part.strip() for part in body.splitlines())):
            if name == 'say' and line.startswith('== '):
                script['say'].append({'part': line[3:]})
            elif name == 'say':
                say, *show = split(line, 3)
                if not show:
                    raise ValueError(f'nothing on screen for "{say[:50]}"')
                script['say'].append({'say': say, 'show': show[0], 'source': (show + [''])[1]})
            elif name == 'facts':
                score, claim, *links = split(line, 4)
                if score not in ('3', '4', '5'):
                    raise ValueError(f'score {score} for "{claim[:50]}": only 3, 4 or 5 can be filmed')
                if not links or not all(link.startswith('http') for link in links):
                    raise ValueError(f'no link for "{claim[:50]}"')
                script['facts'].append({'score': int(score), 'claim': claim, 'links': links})
            elif name == 'notes':
                script['notes'].append(line)
            else:
                raise ValueError(f'no such part: {name}')
    if not script['say']:
        raise ValueError('nothing to say')
    if script['facts'] and not any(row.get('source') for row in script['say']):
        raise ValueError('it has facts, but no source on screen')
    return script


def seconds(script):
    """How long the video takes to say, at 150 words a minute, to the nearest 10 seconds. The lines for its Shorts are not in it."""
    return spoken(halves(script)[0])


def spoken(rows):
    return round(sum(len(row['say'].split()) for row in rows if 'say' in row) / 150 * 6) * 10


def halves(script):
    """The rows of the video itself, and those that only its Shorts need."""
    cut = next((i for i, row in enumerate(script['say']) if row.get('part') == SHORTS), len(script['say']))
    return script['say'][:cut], script['say'][cut:]


def clock(script):
    return minutes(seconds(script))


def minutes(time):
    return f'{time // 60}:{time % 60:02}'


def score(script):
    """A script is only as sure as its weakest fact. None if it has none to check."""
    return min((fact['score'] for fact in script['facts']), default=None)


def slug(title):
    return re.sub(r'[^a-z0-9]+', '-', re.sub("['’]", '', title.lower())).strip('-')


def fact_lines(script):
    if not script['facts']:
        return ['Nothing in this one needs a source.'] + script['notes']
    lines = [f'Confidence: {score(script)} out of 5 (a script gets the score of its weakest fact)']
    if script['again']:
        lines.append('CHECK AGAIN BEFORE FILMING: ' + script['again'])
    lines += [f"{fact['score']}/5  {fact['claim']}" for fact in script['facts']]
    return lines + [SCORES, f"Checked on {script['checked']}, by opening the pages below."] + script['notes']


def source_lines(script):
    return ['Sources:'] + [f"{fact['claim']}: {' and '.join(fact['links'])}" for fact in script['facts']] if script['facts'] else []


def link(url, text):
    """A cell that opens a page."""
    return '=HYPERLINK("{}","{}")'.format(url, text.replace('"', '""')) if url else text


def sheet_row(script, trends, url=''):
    trend = trends.get(script['search'], {})
    change, news = trend.get('change'), trend.get('news')
    name, _, page = script['from'].partition(' | ')
    return [script['title'], link(url, 'Open'), script['category'], script['length'].capitalize(), clock(script),
            trend.get('rating', ''), '' if change is None else f'{change:+}%',
            '' if news is None else '100+' if news >= 100 else news, link(page, name), script['post'], score(script) or '',
            script['again'], script['checked'], 'Ready to film']


def document(script, path):
    from docx import Document
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor
    teal, ink, grey = RGBColor(0x0F, 0x76, 0x6E), RGBColor(0x22, 0x22, 0x2A), RGBColor(0x5B, 0x63, 0x70)

    def put(paragraph, text, size, colour=ink, bold=False, before=0, after=0, keep=False):
        shape, run = paragraph.paragraph_format, paragraph.add_run(text)
        shape.space_before, shape.space_after, shape.line_spacing, shape.keep_with_next = Pt(before), Pt(after), 1.2, keep
        run.font.size, run.font.color.rgb, run.font.bold, run.font.name = Pt(size), colour, bold, 'Lexend'
        return paragraph

    def element(name, **values):
        made = OxmlElement('w:' + name)
        for key, value in values.items():
            made.set(qn('w:' + key), value)
        return made

    doc = Document()
    page = doc.sections[0]
    page.page_width, page.page_height = Pt(595), Pt(842)
    page.left_margin = page.right_margin = Pt(50)
    page.top_margin = page.bottom_margin = Pt(46)
    for style in ('Normal', 'Title', 'Heading 1'):
        fonts = doc.styles[style].element.get_or_add_rPr().find(qn('w:rFonts'))
        if fonts is not None:
            fonts.getparent().remove(fonts)
        doc.styles[style].font.name = 'Lexend'

    def heading(text, before=12):
        return put(doc.add_paragraph(style='Heading 1'), text, 14, teal, True, before=before, after=4, keep=True)

    put(doc.add_paragraph(style='Title'), script['title'], 18, teal, True, after=2)
    extra = spoken(halves(script)[1])
    extra = f', and {minutes(extra)} of lines for the Shorts at the end' if extra else ''
    put(doc.add_paragraph(), f'About {clock(script)}{extra}. Left: what you say. Right: what is on screen.', 9.5, grey, after=4)
    table = None
    for row in script['say']:
        if 'part' in row:
            heading(row['part'])
            table = None
            continue
        if table is None:
            table = doc.add_table(rows=0, cols=2)
            table.autofit = False
            table.columns[0].width, table.columns[1].width = Pt(330), Pt(165)
        line = table.add_row()
        line._tr.get_or_add_trPr().append(element('cantSplit'))
        for cell, width, fill in ((line.cells[0], 330, None), (line.cells[1], 165, 'F1F8F7')):
            cell.width = Pt(width)
            look, borders = cell._tc.get_or_add_tcPr(), element('tcBorders')
            for side in ('top', 'left', 'bottom', 'right'):
                borders.append(element(side, val='single', sz='4', space='0', color='E3E6EA') if side == 'bottom'
                               else element(side, val='nil'))
            look.append(borders)
            if fill:
                look.append(element('shd', val='clear', color='auto', fill=fill))
        put(line.cells[0].paragraphs[0], row['say'], 11.5, before=4, after=4)
        put(line.cells[1].paragraphs[0], row['show'], 9.5, teal, before=4, after=0 if row['source'] else 4)
        if row['source']:
            put(line.cells[1].add_paragraph(), 'Source: ' + row['source'], 9, ink, True, after=4)
    heading('Fact check', before=0).paragraph_format.page_break_before = True
    for text in fact_lines(script):
        put(doc.add_paragraph(), text, 10.5, bold=text.startswith(('Confidence', 'CHECK AGAIN')), after=4)
    if script['facts']:
        heading('Paste into the description')
        for text in source_lines(script):
            put(doc.add_paragraph(), text, 10, after=3)
    doc.save(path)


def main(folder, out, trends=None):
    trends = json.loads(Path(trends).read_text(encoding='utf-8')) if trends else {}
    out, rows, scripts = Path(out), [SHEET], {}
    for path in sorted(Path(folder).rglob('*.txt')):
        try:
            script = read(path.read_text(encoding='utf-8'))
        except ValueError as error:
            raise SystemExit(f'{path}: {error}')
        name = slug(script['title'])
        if name in scripts:
            raise SystemExit(f'{path}: another script is called "{script["title"]}" too')
        scripts[name] = script
    out.mkdir(parents=True, exist_ok=True)
    for name, script in scripts.items():
        document(script, out / (name + '.docx'))
        rows.append(sheet_row(script, trends))
        print(f"{score(script) or '-'}/5  {clock(script):>5}  {script['category']}: {script['title']}")
    with open(out / 'sheet.csv', 'w', encoding='utf-8', newline='') as file:
        csv.writer(file).writerows(rows)
    print(f'{len(scripts)} scripts')


if __name__ == '__main__':
    if len(sys.argv) not in (3, 4):
        raise SystemExit(__doc__)
    main(*sys.argv[1:])

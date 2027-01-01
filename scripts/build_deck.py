"""Five client slides, with every number read from results/. Writes reports/client_deck.pptx."""

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd  # noqa: E402
from lxml import etree  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.chart.data import CategoryChartData  # noqa: E402
from pptx.dml.color import RGBColor  # noqa: E402
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION  # noqa: E402
from pptx.enum.dml import MSO_THEME_COLOR  # noqa: E402
from pptx.enum.shapes import MSO_SHAPE  # noqa: E402
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN  # noqa: E402
from pptx.opc.constants import RELATIONSHIP_TYPE as RT  # noqa: E402
from pptx.util import Inches, Pt  # noqa: E402

from nhsrx import config  # noqa: E402

OUT = config.ROOT / "reports" / "client_deck.pptx"
TABLES = config.ROOT / "results" / "tables"
RESULTS = json.loads((config.ROOT / "results" / "results.json").read_text(encoding="utf-8"))

# Theme: deep teal carries the deck, orange marks the one thing to do.
THEME = {"dk1": "17242A", "lt1": "FFFFFF", "dk2": "0F3D4C", "lt2": "EAF1F2", "accent1": "0F6E7F",
         "accent2": "D9621E", "accent3": "9AA9AE", "accent4": "5B8C5A", "accent5": "7A5C99", "accent6": "B08900",
         "hlink": "0F6E7F", "folHlink": "7A5C99"}
TEXT, WHITE, DEEP, TINT = (MSO_THEME_COLOR.TEXT_1, MSO_THEME_COLOR.BACKGROUND_1,
                           MSO_THEME_COLOR.TEXT_2, MSO_THEME_COLOR.BACKGROUND_2)
TEAL, ORANGE, GREY = MSO_THEME_COLOR.ACCENT_1, MSO_THEME_COLOR.ACCENT_2, MSO_THEME_COLOR.ACCENT_3
CREDIT = ("Source: NHSBSA English Prescribing Dataset. NHSBSA Copyright 2021-2026. Open Government Licence v3.0. "
          "Patient lists: NHS England. Not reviewed or approved by NHSBSA. AI was used to build this.")


def value(key):
    return RESULTS[key]["value"]


def apply_theme(prs):
    part = prs.slide_master.part.part_related_by(RT.THEME)
    ns = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    root = etree.fromstring(part.blob)
    for name, colour in THEME.items():
        node = root.find(f".//a:clrScheme/a:{name}", ns)
        for child in list(node):
            node.remove(child)
        etree.SubElement(node, f"{{{ns['a']}}}srgbClr", val=colour)
    for kind, face in (("majorFont", "Cambria"), ("minorFont", "Calibri")):
        root.find(f".//a:fontScheme/a:{kind}/a:latin", ns).set("typeface", face)
    part._blob = etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def write(slide, x, y, w, h, runs, size=16, colour=TEXT, bold=False, align=PP_ALIGN.LEFT,
          anchor=MSO_ANCHOR.TOP, space=6):
    """runs: a string, or a list of paragraphs given as strings or (text, {options})."""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    frame = box.text_frame
    frame.word_wrap = True
    frame.vertical_anchor = anchor
    for side in ("margin_left", "margin_right", "margin_top", "margin_bottom"):
        setattr(frame, side, 0)
    for index, item in enumerate([runs] if isinstance(runs, str) else runs):
        text, options = item if isinstance(item, tuple) else (item, {})
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.alignment = align
        paragraph.space_after = Pt(options.get("space", space))
        run = paragraph.add_run()
        run.text = text
        run.font.size = Pt(options.get("size", size))
        run.font.bold = options.get("bold", bold)
        run.font.color.theme_color = options.get("colour", colour)
        if options.get("heading"):
            run.font.name = "+mj-lt"
    return box


def card(slide, x, y, w, h, fill=TINT):
    shape = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.theme_color = fill
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def badge(slide, x, y, number, fill=TEAL):
    shape = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(0.46), Inches(0.46))
    shape.fill.solid()
    shape.fill.fore_color.theme_color = fill
    shape.line.fill.background()
    shape.shadow.inherit = False
    frame = shape.text_frame
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.paragraphs[0].alignment = PP_ALIGN.CENTER
    run = frame.paragraphs[0].add_run()
    run.text = str(number)
    run.font.size, run.font.bold = Pt(16), True
    run.font.color.theme_color = WHITE


def bars(slide, x, y, w, h, names, numbers, highlight, fmt, title, top):
    data = CategoryChartData()
    data.categories = names
    data.add_series(title, numbers)
    chart = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h),
                                   data).chart
    chart.has_legend = False
    chart.has_title = False
    chart.font.size = Pt(13)
    chart.font.color.theme_color = TEXT
    category = chart.category_axis
    category.reverse_order = True
    category.format.line.color.theme_color = GREY
    axis = chart.value_axis
    axis.visible = False
    axis.has_major_gridlines = False
    axis.minimum_scale, axis.maximum_scale = 0, top
    plot = chart.plots[0]
    plot.gap_width = 45
    plot.has_data_labels = True
    labels = plot.data_labels
    labels.number_format, labels.number_format_is_linked = fmt, False
    labels.position = XL_LABEL_POSITION.OUTSIDE_END
    for index, point_name in enumerate(names):
        fill = plot.series[0].points[index].format.fill
        fill.solid()
        fill.fore_color.theme_color = highlight if point_name in highlight_names else GREY
    slide.shapes[-1].name = title
    return chart


highlight_names = set()


def new_slide(prs, title, notes, dark=False):
    slide = prs.slides.add_slide(prs.slide_layouts[5])
    if dark:
        slide.background.fill.solid()
        slide.background.fill.fore_color.theme_color = DEEP
    heading = slide.shapes.title
    heading.text = title
    if dark:
        heading.text_frame.paragraphs[0].runs[0].font.color.theme_color = WHITE
    slide.notes_slide.notes_text_frame.text = notes
    write(slide, 0.6, 7.02, 12.1, 0.25, CREDIT, size=10, colour=TINT if dark else DEEP)
    return slide


def set_up():
    prs = Presentation()
    apply_theme(prs)
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    layout = prs.slide_layouts[5]
    for shape in layout.placeholders:
        if shape.placeholder_format.type == 1:  # title
            shape.left, shape.top = Inches(0.6), Inches(0.4)
            shape.width, shape.height = Inches(12.1), Inches(1.0)
            frame = shape.text_frame
            frame.margin_left = frame.margin_right = 0
            frame.vertical_anchor = MSO_ANCHOR.MIDDLE
            style = shape.element.find(".//{http://schemas.openxmlformats.org/drawingml/2006/main}lstStyle")
            ns = "http://schemas.openxmlformats.org/drawingml/2006/main"
            level = style.find(f"{{{ns}}}lvl1pPr")
            if level is None:
                level = etree.SubElement(style, f"{{{ns}}}lvl1pPr")
            level.set("algn", "l")
            defaults = etree.SubElement(level, f"{{{ns}}}defRPr", sz="3200", b="1")
            fill = etree.SubElement(defaults, f"{{{ns}}}solidFill")
            etree.SubElement(fill, f"{{{ns}}}schemeClr", val="tx2")
        elif shape.placeholder_format.type in (13, 15, 16):  # number, footer, date
            shape.element.getparent().remove(shape.element)
    return prs


def build():
    global highlight_names
    groups = pd.read_csv(TABLES / "21_groups_2026_27.csv", index_col="group")
    areas = pd.read_csv(TABLES / "22_group_areas_2026_27.csv")
    big = groups.loc["large and climbing"]
    small = groups.loc["smaller and climbing"]
    flat = groups.loc["large, not climbing fast"]
    base = 100 * value("test_main_base_rate")
    rule = 100 * value("test_main_measured_half_year_rise_top10_precision")
    fitted = 100 * value("test_main_measured_model_top10_precision")
    gap = value("test_main_measured_top10_difference_range")
    prs = set_up()

    # 1. The answer
    slide = new_slide(prs, "Visit larger practices whose prescribing is already climbing", dark=True, notes=(
        "The group is: practices in the top 10% for the rise in items per 1,000 patients from November-April to "
        "May-October, with a list at or above the middle practice. The group figure was worked out after the "
        "one-time test, so treat it as a guide. The rule itself, without the size split, was tested once."))
    write(slide, 0.6, 1.65, 11.5, 0.9, "GP practices in England, GLP-1 medicines and tirzepatide. "
          "Where a limited sales team should go between November 2026 and October 2027.", size=18, colour=TINT)
    write(slide, 0.6, 2.9, 5.6, 1.4, f"{big['test_clear_pct']:.1f}%", size=88, colour=ORANGE, bold=True)
    write(slide, 0.6, 4.45, 5.2, 1.0, "of these practices clearly increased their prescribing the following year",
          size=20, colour=WHITE)
    write(slide, 7.0, 2.9, 5.6, 1.4, f"{base:.1f}%", size=88, colour=GREY, bold=True)
    write(slide, 7.0, 4.45, 5.2, 1.0, "of all practices did", size=20, colour=WHITE)
    write(slide, 0.6, 5.85, 12.1, 0.8, f"This year that group holds {int(big['practices'])} practices. "
          "Figures are from 2025-26; the group was defined after our one test, so treat it as a guide.",
          size=16, colour=TINT)

    # 2. The evidence
    order = ["half_year_rise", "model", "grew_most", "highest_rate", "biggest_list"]
    labels = {"half_year_rise": "Rose most in the last half year", "model": "Our statistical model",
              "grew_most": "Grew most last year", "highest_rate": "Prescribes most now",
              "biggest_list": "Biggest practices"}
    highlight_names = {labels["half_year_rise"]}
    slide = new_slide(prs, "A one-line rule did as well as our model", notes=(
        "Each method picked the top 10% of practices using data to October 2025, then was compared once with "
        f"November 2025 to October 2026. Model minus rule: {100 * gap[0]:.1f} points, 95% range "
        f"{100 * gap[1]:.1f} to {100 * gap[2]:.1f}. The rule was added after looking at earlier years and before "
        f"the test. Against the three rules first planned, the model led by "
        f"{value('test_main_model_minus_best_of_three_planned_rules_points')} points. Without tirzepatide the model "
        "was ahead of the rule."))
    write(slide, 0.6, 1.6, 7.3, 0.4, "Share of each method's picks that clearly increased", size=16, colour=DEEP,
          bold=True)
    bars(slide, 0.5, 2.05, 7.5, 4.6, [labels[k] for k in order],
         [round(100 * value(f"test_main_measured_{k}_top10_precision"), 1) for k in order],
         ORANGE, '0.0"%"', "Share of picks that clearly increased", 90)
    card(slide, 8.4, 1.6, 4.35, 5.05)
    write(slide, 8.7, 1.85, 3.8, 4.6, [
        ("How we tested it", {"size": 20, "bold": True, "colour": DEEP, "heading": True, "space": 12}),
        f"Each method chose {value('test_main_measured_model_top10_selected')} of "
        f"{value('test_main_practices'):,} practices.",
        "\"Clearly increased\" means a rise in the top quarter of all practices, and bigger than normal month-to-month "
        "noise.",
        f"The test ran once, on a year neither the rule nor the model had seen. All practices: {base:.1f}%.",
        (f"Rule {rule:.1f}%, model {fitted:.1f}%: too close to call.", {"bold": True, "space": 10}),
        "So use the rule. Anyone can check it with one subtraction.",
        ("We added the rule after seeing earlier years, before the test.", {"size": 12, "colour": DEEP}),
    ], size=15, space=10)

    # 3. Who to visit
    slide = new_slide(prs, "Start with large climbers, then smaller ones", notes=(
        "Climbing means top 10% for half-year rise. Large means a list at or above the middle practice. The third "
        "group is the biggest 10% of practices that are not climbing. Last year's figures apply the same definitions "
        "to 2024-25 data and follow them through 2025-26. They are exploratory because the groups were defined after "
        "the test."))
    header = ["Group", "Practices now", "Typical patient list", "Items per 1,000 patients, latest year",
              "Clearly increased last year", "Extra items per practice last year", "What to do"]
    rows = [header]
    for name, row, action in (("Large and climbing", big, "Visit first"),
                              ("Smaller and climbing", small, "Visit next, as capacity allows"),
                              ("Large, not climbing fast", flat, "Only if total volume is the aim")):
        rows.append([name, f"{int(row['practices'])}", f"{row['median_patients']:,.0f}", f"{row['median_rate']:.0f}",
                     f"{row['test_clear_pct']:.1f}%", f"{row['test_extra_items_each']:.0f}", action])
    table = slide.shapes.add_table(len(rows), len(header), Inches(0.6), Inches(1.75), Inches(12.1),
                                   Inches(3.2)).table
    for column, width in enumerate((2.55, 1.2, 1.45, 1.65, 1.45, 1.55, 2.25)):
        table.columns[column].width = Inches(width)
    for r, cells in enumerate(rows):
        for c, text in enumerate(cells):
            cell = table.cell(r, c)
            cell.fill.solid()
            cell.fill.fore_color.theme_color = DEEP if r == 0 else (TINT if r == 1 else WHITE)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell.text = text
            paragraph = cell.text_frame.paragraphs[0]
            paragraph.alignment = PP_ALIGN.LEFT if c in (0, 6) else PP_ALIGN.RIGHT
            paragraph.runs[0].font.size = Pt(13 if r == 0 else 16)
            paragraph.runs[0].font.bold = r == 0 or c == 0
            paragraph.runs[0].font.color.theme_color = WHITE if r == 0 else TEXT
    badge(slide, 0.6, 5.35, "!", ORANGE)
    write(slide, 1.25, 5.35, 11.2, 1.2, [
        f"Smaller climbers were nearly as likely to grow, but each added less than half as many items "
        f"({small['test_extra_items_each']:.0f} against {big['test_extra_items_each']:.0f}).",
        "Last year's columns are exploratory: these groups were drawn up after the test."], size=16)

    # 4. Where
    shown = pd.concat([areas.head(6), areas.tail(4)])
    short = {"Bath and North East Somerset, Swindon and Wiltshire": "Bath, NE Somerset, Swindon, Wiltshire"}
    names = [short.get(a, a) for a in shown["area"]]
    highlight_names = set(names[:6])
    top = areas.iloc[0]
    slide = new_slide(prs, "The opportunity is uneven across England", notes=(
        "Share of each Integrated Care Board area's practices that fall in the two climbing groups. England is 10% "
        f"by construction. Six highest and four lowest of {len(areas)} areas; the rest are in the project files."))
    write(slide, 0.6, 1.6, 8.0, 0.4, "Practices in a climbing group: six highest and four lowest areas", size=16,
          colour=DEEP, bold=True)
    bars(slide, 0.5, 2.05, 8.3, 4.7, names, list(shown["climbing_pct"]), TEAL, '0.0"%"',
         "Share of practices climbing, by area", float(shown["climbing_pct"].max()) * 1.2)
    card(slide, 9.2, 1.6, 3.55, 5.05)
    write(slide, 9.45, 1.85, 3.1, 4.6, [
        (f"{top['climbing_pct']:.0f}%", {"size": 60, "bold": True, "colour": TEAL, "space": 2}),
        f"of practices in {top['area']} are climbing ({int(top['climbing'])} of {int(top['practices'])}).",
        "Across England the figure is 10%.",
        ("Plan territories around this. An even spread of visits would miss it.", {"bold": True}),
    ], size=16, space=12)

    # 5. Test it, and what we cannot promise
    slide = new_slide(prs, "Test the advice before scaling it up", notes=(
        "Sources. NICE type 2 diabetes update, February 2026 (summary): "
        "https://diabetesonthenet.com/diabetes-primary-care/factsheet-nice-ng28-feb-2026/ . NHS funding of "
        "tirzepatide for obesity in primary care from 23 June 2025 (summary): "
        "https://diabetesonthenet.com/diabetes-primary-care/tirzepatide-rollout-nhs-england/ . NICE-recommended "
        "medicines normally funded within three months: https://www.gov.uk/government/publications/"
        "supplements-to-the-nhs-constitution-for-england/the-handbook-to-the-nhs-constitution-for-england . "
        "ABPI Code 2024: https://www.abpi.org.uk/reputation/abpi-2024-code-of-practice/ . The pilot size is a rough "
        "estimate: it assumes the spread seen in 2025-26 and treats practices as independent."))
    write(slide, 0.6, 1.6, 6.0, 0.4, "A one-year pilot", size=20, colour=DEEP, bold=True)
    each = value("pilot_practices_per_arm")
    steps = [f"Split the large climbers at random into two halves of {each}.",
             "Visit one half. Leave the other as the comparison.",
             f"Compare after 12 months. There is a good chance of detecting a difference of about "
             f"{value('pilot_detectable_difference_per_1000'):.0f} items per 1,000 patients, against an average rise "
             f"of {value('pilot_mean_rise_per_1000'):.0f}."]
    for number, text in enumerate(steps, 1):
        y = 2.2 + (number - 1) * 1.0
        badge(slide, 0.6, y, number)
        write(slide, 1.25, y + 0.02, 5.2, 0.9, text, size=16)
    write(slide, 0.6, 5.35, 5.9, 1.3, [
        ("Data worth buying next", {"bold": True}),
        "Sales call records, local formularies, diabetes patient numbers, hospital and private prescribing."], size=15)
    card(slide, 7.0, 1.6, 5.75, 5.05)
    write(slide, 7.3, 1.85, 5.2, 4.7, [
        ("What this cannot tell you", {"size": 20, "bold": True, "colour": DEEP, "heading": True, "space": 12}),
        "Whether a visit changes prescribing. We predict growth, not the effect of selling.",
        "How much is for diabetes. Tirzepatide is also funded for obesity since June 2025.",
        "Whether the pattern lasts. It is one test year, during fast growth.",
        "Anything about hospital or private prescribing, or about individual patients.",
        "Much is decided above the practice: NICE guidance and local funding.",
        ("All promotion must follow the ABPI Code of Practice.", {"bold": True}),
    ], size=15, space=10)
    details = prs.core_properties  # replace the library's template values
    details.title, details.author, details.last_modified_by, details.comments = (
        "Which GP practices should a diabetes sales team visit?", "", "", "")
    details.created = details.modified = datetime.now()
    return prs


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    build().save(OUT)
    print("saved", OUT)


if __name__ == "__main__":
    main()

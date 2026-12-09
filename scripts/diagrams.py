"""ER, Use Case және Activity диаграммаларын Graphviz арқылы құру (docs/diagrams/*.png)."""
import os
import re
import subprocess

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "diagrams")
os.makedirs(OUT, exist_ok=True)
FONT = "DejaVu Sans"


def render(name, dot):
    path = os.path.join(OUT, name + ".dot")
    with open(path, "w", encoding="utf-8") as f:
        f.write(dot)
    subprocess.run(["dot", "-Tpng", "-Gdpi=150", path, "-o", os.path.join(OUT, name + ".png")], check=True)
    print("✓", name)


# ------------------------------------------------------------------ ER (schema.sql негізінде)
def er():
    sql = open(os.path.join(ROOT, "schema.sql"), encoding="utf-8").read()
    tables, edges = {}, []
    for m in re.finditer(r"CREATE TABLE (\w+) \((.*?)\n\);", sql, re.S):
        name, body = m.group(1), m.group(2)
        cols = []
        pk_line = re.search(r"PRIMARY KEY \(([^)]*)\)", body)
        pks = [c.strip() for c in pk_line.group(1).split(",")] if pk_line else []
        for line in body.splitlines():
            line = line.strip().rstrip(",")
            cm = re.match(r"^(\w+)\s+(INTEGER|TEXT|REAL)(.*)$", line)
            if not cm:
                continue
            col, typ, rest = cm.groups()
            ref = re.search(r"REFERENCES (\w+)", rest)
            key = "PK" if "PRIMARY KEY" in rest or col in pks else ("FK" if ref else "")
            if ref:
                edges.append((name, col, ref.group(1)))
            cols.append((key, col, typ))
        tables[name] = cols
    rows = []
    for t, cols in tables.items():
        cells = "".join(
            f'<TR><TD ALIGN="LEFT" PORT="{c}"><FONT COLOR="{"#b7791f" if k == "PK" else "#2b6cb0" if k == "FK" else "#333333"}">'
            f'{"<B>" + k + "</B> " if k else ""}{c}</FONT></TD><TD ALIGN="LEFT"><FONT COLOR="#888888">{ty}</FONT></TD></TR>'
            for k, c, ty in cols)
        rows.append(f'{t} [label=<<TABLE BORDER="0" CELLBORDER="1" CELLSPACING="0" CELLPADDING="4">'
                    f'<TR><TD COLSPAN="2" BGCOLOR="#1f5fbf"><FONT COLOR="white"><B>{t}</B></FONT></TD></TR>{cells}</TABLE>>];')
    es = [f'{a}:{c} -> {b}:id [arrowhead=none, arrowtail=crow, dir=both, color="#5a6a85"];' if False else
          f'{a} -> {b} [arrowhead=tee, arrowtail=crow, dir=both, color="#5a6a85"];' for a, c, b in edges]
    render("er_diagram", "digraph ER {\n rankdir=LR; graph [fontname=\"%s\", nodesep=0.4, ranksep=0.9, splines=true];\n"
           " node [shape=plaintext, fontname=\"%s\", fontsize=10]; edge [fontname=\"%s\"];\n %s\n %s\n}"
           % (FONT, FONT, FONT, "\n ".join(rows), "\n ".join(sorted(set(es)))))


# ------------------------------------------------------------------ Use Case
def usecase():
    actors = {"A": "Әкімші", "M": "Элективтерге\nжауапты маман", "T": "Оқытушы", "S": "Студент"}
    uc = {
        "u1": "Жүйеге кіру\n(авторизация)", "u2": "Пайдаланушылар мен\nрөлдерді басқару", "u3": "Анықтамалықтарды\nжүргізу",
        "u4": "Әрекеттер журналын\nқарау", "u5": "Элективті пәнді\nкаталогқа ұсыну", "u6": "Каталогты келісу\nжәне бекіту",
        "u7": "Тіркеу науқанын\nашу / жабу", "u8": "Өтінімдерді қарау\n(растау/қабылдамау)", "u9": "Ағындарды\nқалыптастыру",
        "u10": "Студенттерді\nқайта бөлу", "u11": "Оқытушыны ағынға\nтағайындау", "u12": "Есептер құру\nжәне экспорттау",
        "u13": "Каталогты қарау", "u14": "Пән таңдау\n(басымдықпен)", "u15": "Өтінімді\nқайтарып алу",
        "u16": "Өз ағындарын\nқарау", "u17": "Деректерді тексеру\n(валидация)",
    }
    links = {"A": ["u1", "u2", "u3", "u4", "u12"], "M": ["u1", "u6", "u7", "u8", "u9", "u10", "u11", "u12", "u5"],
             "T": ["u1", "u5", "u13", "u16"], "S": ["u1", "u14", "u15", "u13"]}
    lines = ['digraph UC { rankdir=LR; graph [fontname="%s", nodesep=0.25, ranksep=1.6];' % FONT,
             ' node [fontname="%s", fontsize=11]; edge [color="#5a6a85", arrowhead=none];' % FONT]
    for k, v in actors.items():
        lines.append(f' {k} [shape=none, image="", label="☺\\n{v}", fontsize=13];')
    lines.append(' subgraph cluster_sys { label="АРМ «Элективті пәндерге жауапты маман»"; style="rounded"; color="#1f5fbf"; fontsize=14;')
    for k, v in uc.items():
        lines.append(f'  {k} [shape=ellipse, style=filled, fillcolor="#eaf1fc", color="#1f5fbf", label="{v}"];')
    lines.append(' }')
    for a, us in links.items():
        for u in us:
            lines.append(f' {a} -> {u};')
    lines += [' u14 -> u17 [style=dashed, arrowhead=vee, label="«include»", fontsize=9];',
              ' u5 -> u17 [style=dashed, arrowhead=vee, label="«include»", fontsize=9];',
              ' u10 -> u9 [style=dashed, arrowhead=vee, label="«extend»", fontsize=9];', '}']
    render("use_case", "\n".join(lines))


# ------------------------------------------------------------------ Activity: элективтерді таңдау және ағын құру
def activity():
    render("activity_campaign", """digraph ACT { rankdir=TB; graph [fontname="%(f)s", nodesep=0.5, ranksep=0.35];
 node [fontname="%(f)s", fontsize=11, shape=box, style="rounded,filled", fillcolor="#eaf1fc", color="#1f5fbf"];
 edge [color="#43506a", fontname="%(f)s", fontsize=10];
 start [shape=circle, label="", width=0.25, style=filled, fillcolor=black];
 a1 [label="Маман: семестр құрып,\\nтіркеу мерзімін белгілейді"];
 a2 [label="Оқытушы: элективті пәнді\\nкаталогқа ұсынады (Жоба)"];
 a3 [label="Келісуге жіберу (Келісуде)"];
 d1 [shape=diamond, label="Маман\\nбекіте ме?", fillcolor="#fdf2dc", color="#b7791f"];
 a4 [label="Себебі жазылып,\\nқабылданбайды"];
 a5 [label="Пән бекітіледі (Бекітілді)"];
 a6 [label="Маман: тіркеуді ашады\\n(Тіркеу ашық)"];
 a7 [label="Студент: пәнді таңдап,\\nбасымдығын көрсетеді"];
 d2 [shape=diamond, label="Тексеру:\\nмерзім, курс, ББ, лимит,\\nбасымдық, пререквизит", fillcolor="#fdf2dc", color="#b7791f"];
 a8 [label="Қате туралы хабарлама"];
 a9 [label="Өтінім тіркеледі (Жіберілді)"];
 a10 [label="Маман: өтінімдерді растайды\\n/ қабылдамайды"];
 a11 [label="Тіркеу жабылады (Тіркеу жабық)"];
 a12 [label="Әр пән бойынша расталған\\nөтінімдер саны есептеледі"];
 d3 [shape=diamond, label="Өтінім саны ≥\\nминимум?", fillcolor="#fdf2dc", color="#b7791f"];
 a13 [label="Пән ашылмайды (Ашылмады),\\nстуденттер қайта бөлінеді"];
 a14 [label="ceil(n / max) ағын құрылады,\\nстуденттер басымдық пен GPA\\nбойынша бөлінеді"];
 a15 [label="Ағынға оқытушы тағайындалып,\\nағын бекітіледі"];
 a16 [label="Есептер қалыптастырылады"];
 end [shape=doublecircle, label="", width=0.2, style=filled, fillcolor=black];
 start -> a1 -> a2 -> a3 -> d1;
 d1 -> a4 [label="жоқ"]; a4 -> a2 [style=dashed, label="түзету"];
 d1 -> a5 [label="иә"]; a5 -> a6 -> a7 -> d2;
 d2 -> a8 [label="қате"]; a8 -> a7 [style=dashed];
 d2 -> a9 [label="дұрыс"]; a9 -> a10 -> a11 -> a12 -> d3;
 d3 -> a13 [label="жоқ"]; d3 -> a14 [label="иә"];
 a13 -> a15; a14 -> a15 -> a16 -> end;
}""" % {"f": FONT})


# ------------------------------------------------------------------ каталог позициясының күйлері
def states():
    render("state_catalog", """digraph ST { rankdir=LR; graph [fontname="%(f)s"];
 node [fontname="%(f)s", fontsize=11, shape=box, style="rounded,filled", fillcolor="#eaf1fc", color="#1f5fbf"];
 edge [fontname="%(f)s", fontsize=9, color="#43506a"];
 s [shape=circle, label="", width=0.2, style=filled, fillcolor=black];
 s -> "Жоба" -> "Келісуде" [label="жіберу"]; "Келісуде" -> "Бекітілді" [label="бекіту"];
 "Келісуде" -> "Қабылданбады" [label="қабылдамау"]; "Қабылданбады" -> "Келісуде" [label="қайта жіберу"];
 "Бекітілді" -> "Жоба" [label="жобаға қайтару", style=dashed];
 "Бекітілді" -> "Ағын құрылды" [label="өтінім ≥ мин."]; "Бекітілді" -> "Ашылмады" [label="өтінім < мин."];
}""" % {"f": FONT})


if __name__ == "__main__":
    er(); usecase(); activity(); states()

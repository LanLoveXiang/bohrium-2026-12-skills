#!/usr/bin/env python3
"""论文转学术PPT：由页级大纲 JSON 生成真实可编辑 PPTX + HTML + 证据映射 + 渲染预览。

标准库 only（zipfile 写 OpenXML）。两种模式：
1) 无模板：生成 16:9 母版/版式/主题齐全的最小 PPTX；
2) --template 给定模板/起始 deck：保留其 theme/slideMaster/slideLayout（母版与版式、
   页脚、配色原样继承），只替换幻灯片内容，标题/正文写入版式版式框。
--render 时若环境有 soffice，用 LibreOffice 把 PPTX 渲染为 PDF 并以 pdftoppm 出 PNG 预览；
无 soffice 时在 manifest 里如实记录 render_status=unavailable，不假装已渲染。

输入 pages.json:
{"paper_title":"...","audience":"...","talk_minutes":12,"slide_count_target":10,
 "pages":[{"title_claim":"结论句标题","bullets":["要点"],"evidence":"图2/表1",
            "source_locator":"第3节第2段","notes":"讲解备注（不复述页面）","minutes":1.5,
            "figure_ref":"图2"}]}
用法: build_deck.py pages.json --outdir /app/output [--template t.pptx] [--render]
      build_deck.py --self-test
"""
import argparse, csv, html, io, json, os, re, shutil, subprocess, sys, tempfile, zipfile
import xml.etree.ElementTree as ET
from xml.sax.saxutils import escape

NS = {"a": "http://schemas.openxmlformats.org/drawingml/2006/main",
      "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
      "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
      "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
      "ct": "http://schemas.openxmlformats.org/package/2006/content-types"}
XML_DECL = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
EMU_W, EMU_H = 12192000, 6858000  # 16:9

def paras(texts, size, bold=False, space_after=600):
    out = []
    for t in texts:
        out.append(
            f'<a:p><a:pPr spcAft="{space_after}"><a:buNone/></a:pPr>'
            f'<a:r><a:rPr lang="zh-CN" sz="{size}"{" b=\"1\"" if bold else ""}/>'
            f'<a:t>{escape(str(t))}</a:t></a:r></a:p>')
    return "".join(out) or '<a:p><a:endParaRPr lang="zh-CN"/></a:p>'

def shape(sid, name, x, y, cx, cy, texts, size, bold=False, ph=None):
    ph_xml = f'<p:nvPr><p:ph {ph}/></p:nvPr>' if ph else '<p:nvPr/>'
    return (f'<p:sp><p:nvSpPr><p:cNvPr id="{sid}" name="{name}"/><p:cNvSpPr>{ph_xml}</p:cNvSpPr></p:nvSpPr>'
            f'<p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{cx}" cy="{cy}"/></a:xfrm>'
            f'<a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr>'
            f'<p:txBody><a:bodyPr wrap="square"><a:normAutofit/></a:bodyPr><a:lstStyle/>'
            f'{paras(texts, size, bold)}</p:txBody></p:sp>')

def slide_xml(page, idx, total, use_placeholders=False, slide_w=EMU_W, slide_h=EMU_H):
    title = page.get("title_claim") or page.get("title") or f"第{idx}页"
    bullets = [f"• {b}" for b in (page.get("bullets") or [])]
    ev = page.get("evidence") or page.get("figure_ref") or ""
    loc = page.get("source_locator") or ""
    footer = "  |  ".join(x for x in [f"证据：{ev}" if ev else "", loc, f"{idx}/{total}"] if x)
    mx, my = int(slide_w * 0.06), int(slide_h * 0.06)
    if use_placeholders:
        shapes = (shape(2, "Title", mx, my, slide_w - 2 * mx, int(slide_h * 0.16), [title], 2800, True,
                        'type="title" idx="0"')
                  + shape(3, "Body", mx, int(slide_h * 0.26), slide_w - 2 * mx, int(slide_h * 0.58),
                          bullets, 1800, False, 'type="body" idx="1"'))
    else:
        shapes = (shape(2, "Title", mx, my, slide_w - 2 * mx, int(slide_h * 0.16), [title], 2800, True)
                  + shape(3, "Body", mx, int(slide_h * 0.26), slide_w - 2 * mx, int(slide_h * 0.58),
                          bullets, 1800))
    shapes += shape(4, "EvidenceFooter", mx, int(slide_h * 0.88), slide_w - 2 * mx,
                    int(slide_h * 0.08), [footer], 1000)
    return (XML_DECL + f'<p:sld xmlns:a="{NS["a"]}" xmlns:p="{NS["p"]}" xmlns:r="{NS["r"]}">'
            f'<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            f'<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            f'<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            f'{shapes}</p:spTree></p:cSld></p:sld>')

def notes_xml(page):
    notes = page.get("notes") or ""
    ev = page.get("evidence") or ""
    texts = [t for t in [notes, f"证据定位：{ev} {page.get('source_locator','')}".strip()] if t]
    return (XML_DECL + f'<p:notes xmlns:a="{NS["a"]}" xmlns:p="{NS["p"]}" xmlns:r="{NS["r"]}">'
            f'<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            f'<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            f'<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            + shape(2, "Notes", 685800, 4114800, 5486400, 3657600, texts, 1400)
            + '</p:spTree></p:cSld></p:notes>')

def rels_xml(items):
    body = "".join(f'<Relationship Id="{i}" Type="{t}" Target="{escape(tgt)}"/>' for i, t, tgt in items)
    return XML_DECL + f'<Relationships xmlns="{NS["rel"]}">{body}</Relationships>'

RT = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/"
THEME_XML = XML_DECL + f'''<a:theme xmlns:a="{NS['a']}" name="Academic"><a:themeElements>
<a:clrScheme name="Academic"><a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1>
<a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="1F3864"/></a:dk2>
<a:lt2><a:srgbClr val="D9E2F3"/></a:lt2><a:accent1><a:srgbClr val="2E75B6"/></a:accent1>
<a:accent2><a:srgbClr val="ED7D31"/></a:accent2><a:accent3><a:srgbClr val="A5A5A5"/></a:accent3>
<a:accent4><a:srgbClr val="FFC000"/></a:accent4><a:accent5><a:srgbClr val="5B9BD5"/></a:accent5>
<a:accent6><a:srgbClr val="70AD47"/></a:accent6><a:hlink><a:srgbClr val="0563C1"/></a:hlink>
<a:folHlink><a:srgbClr val="954F72"/></a:folHlink></a:clrScheme>
<a:fontScheme name="Academic"><a:majorFont><a:latin typeface="Calibri"/><a:ea typeface="Microsoft YaHei"/></a:majorFont>
<a:minorFont><a:latin typeface="Calibri"/><a:ea typeface="Microsoft YaHei"/></a:minorFont></a:fontScheme>
<a:fmtScheme name="Academic"><a:fillStyleLst>
<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
<a:gradFill rotWithShape="1"><a:gsLst><a:gs pos="0"><a:schemeClr val="phClr"/></a:gs>
<a:gs pos="100000"><a:schemeClr val="phClr"><a:lumMod val="50000"/></a:schemeClr></a:gs></a:gsLst>
<a:lin ang="5400000" scaled="1"/></a:gradFill>
<a:solidFill><a:schemeClr val="phClr"><a:lumMod val="80000"/></a:schemeClr></a:solidFill></a:fillStyleLst>
<a:lnStyleLst>
<a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>
<a:ln w="25400"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>
<a:ln w="38100"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>
<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle>
<a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>
<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>
<a:solidFill><a:schemeClr val="phClr"><a:lumMod val="95000"/></a:schemeClr></a:solidFill>
<a:solidFill><a:schemeClr val="phClr"><a:lumMod val="90000"/></a:schemeClr></a:solidFill></a:bgFillStyleLst>
</a:fmtScheme></a:themeElements></a:theme>'''

def master_xml():
    return (XML_DECL + f'<p:sldMaster xmlns:a="{NS["a"]}" xmlns:p="{NS["p"]}" xmlns:r="{NS["r"]}">'
            '<p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill>'
            '<a:effectLst/></p:bgPr></p:bg><p:spTree>'
            '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld>'
            '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2"'
            ' accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6"'
            ' hlink="hlink" folHlink="folHlink"/>'
            '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
            '<p:txStyles><p:titleStyle><a:lvl1pPr><a:defRPr sz="2800" b="1">'
            '<a:solidFill><a:srgbClr val="1F3864"/></a:solidFill></a:defRPr></a:lvl1pPr></p:titleStyle>'
            '<p:bodyStyle><a:lvl1pPr><a:defRPr sz="1800"/></a:lvl1pPr></p:bodyStyle>'
            '<p:otherStyle><a:lvl1pPr><a:defRPr sz="1200"/></a:lvl1pPr></p:otherStyle></p:txStyles>'
            '</p:sldMaster>')

def layout_xml():
    return (XML_DECL + f'<p:sldLayout xmlns:a="{NS["a"]}" xmlns:p="{NS["p"]}" xmlns:r="{NS["r"]}" type="titleAndContent">'
            '<p:cSld name="Title and Content"><p:spTree>'
            '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            + shape(2, "Title", 731520, 411480, 10744200, 1097280, [""], 2800, True, 'type="title" idx="0"')
            + shape(3, "Body", 731520, 1783080, 10744200, 3977640, [""], 1800, False, 'type="body" idx="1"')
            + '</p:spTree></p:cSld></p:sldLayout>')

def content_types(n_slides, extra_overrides=None, defaults=None):
    d = defaults or [("rels", "application/vnd.openxmlformats-package.relationships+xml"),
                     ("xml", "application/xml")]
    ov = [("/ppt/presentation.xml", "application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"),
          ("/ppt/slideMasters/slideMaster1.xml", "application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"),
          ("/ppt/slideLayouts/slideLayout1.xml", "application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"),
          ("/ppt/theme/theme1.xml", "application/vnd.openxmlformats-officedocument.theme+xml")]
    for i in range(1, n_slides + 1):
        ov.append((f"/ppt/slides/slide{i}.xml",
                   "application/vnd.openxmlformats-officedocument.presentationml.slide+xml"))
        ov.append((f"/ppt/notesSlides/notesSlide{i}.xml",
                   "application/vnd.openxmlformats-officedocument.presentationml.notesSlide+xml"))
    if extra_overrides:
        ov = extra_overrides + [o for o in ov if o[0].startswith(("/ppt/slides/", "/ppt/notesSlides/"))]
    body = "".join(f'<Default Extension="{e}" ContentType="{c}"/>' for e, c in d)
    body += "".join(f'<Override PartName="{p}" ContentType="{c}"/>' for p, c in ov)
    return XML_DECL + f'<Types xmlns="{NS["ct"]}">{body}</Types>'

def presentation_xml(n_slides, slide_w=EMU_W, slide_h=EMU_H, master_rid="rId1", first_slide_rid=2):
    ids = "".join(f'<p:sldId id="{255 + i}" r:id="rId{first_slide_rid + i - 1}"/>' for i in range(1, n_slides + 1))
    return (XML_DECL + f'<p:presentation xmlns:a="{NS["a"]}" xmlns:p="{NS["p"]}" xmlns:r="{NS["r"]}">'
            f'<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="{master_rid}"/></p:sldMasterIdLst>'
            f'<p:sldIdLst>{ids}</p:sldIdLst>'
            f'<p:sldSz cx="{slide_w}" cy="{slide_h}"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>')

def build_pptx(data, out_path, template=None):
    pages = data.get("pages") or []
    if not pages:
        raise ValueError("pages 为空：先产出页级大纲再生成 PPTX，不生成空 deck")
    n = len(pages)
    parts = {}  # name -> bytes
    slide_w, slide_h, use_ph, template_info = EMU_W, EMU_H, False, None
    if template:
        with zipfile.ZipFile(template) as z:
            names = z.namelist()
            pres = ET.fromstring(z.read("ppt/presentation.xml"))
            sz = pres.find("p:sldSz", NS)
            if sz is not None:
                slide_w, slide_h = int(sz.get("cx")), int(sz.get("cy"))
            layouts = sorted(x for x in names if re.match(r"ppt/slideLayouts/slideLayout\d+\.xml$", x))
            if not layouts:
                raise ValueError("模板无 slideLayout，无法继承版式")
            layout_part = layouts[0]
            for name in names:
                if re.match(r"ppt/(slides|notesSlides)/", name) or name in (
                        "[Content_Types].xml", "ppt/presentation.xml", "ppt/_rels/presentation.xml.rels"):
                    continue
                parts[name] = z.read(name)
            # 保留模板 content types（去掉旧 slide/notes override），稍后追加新页
            ct = ET.fromstring(z.read("[Content_Types].xml"))
            defaults = [(d.get("Extension"), d.get("ContentType")) for d in ct.findall("ct:Default", NS)]
            kept = [(o.get("PartName"), o.get("ContentType")) for o in ct.findall("ct:Override", NS)
                    if not re.match(r"/ppt/(slides|notesSlides)/", o.get("PartName") or "")]
            pres_rels = ET.fromstring(z.read("ppt/_rels/presentation.xml.rels"))
            kept_rels = [(r.get("Id"), r.get("Type"), r.get("Target")) for r in pres_rels
                         if not (r.get("Type") or "").endswith("/slide")]
            master_rid = next((i for i, t, _ in kept_rels if t.endswith("/slideMaster")), "rId1")
            used = {int(re.match(r"rId(\d+)", i).group(1)) for i, _, _ in kept_rels if re.match(r"rId\d+$", i or "")}
            first_rid = max(used or {0}) + 1
        layout_target = "../" + layout_part[len("ppt/"):]
        use_ph = True
        template_info = {"template": os.path.basename(template), "layout_used": layout_part,
                         "slide_size_emu": [slide_w, slide_h],
                         "master_layout_theme_preserved": True}
        parts["[Content_Types].xml"] = content_types(n, kept, defaults).encode()
        parts["ppt/presentation.xml"] = presentation_xml(n, slide_w, slide_h, master_rid, first_rid).encode()
        parts["ppt/_rels/presentation.xml.rels"] = rels_xml(
            kept_rels + [(f"rId{first_rid + i - 1}", RT + "slide", f"slides/slide{i}.xml")
                         for i in range(1, n + 1)]).encode()
    else:
        layout_target = "../slideLayouts/slideLayout1.xml"
        parts["[Content_Types].xml"] = content_types(n).encode()
        parts["_rels/.rels"] = rels_xml([("rId1", RT + "officeDocument", "ppt/presentation.xml")]).encode()
        parts["ppt/presentation.xml"] = presentation_xml(n).encode()
        parts["ppt/_rels/presentation.xml.rels"] = rels_xml(
            [("rId1", RT + "slideMaster", "slideMasters/slideMaster1.xml")]
            + [(f"rId{i + 1}", RT + "slide", f"slides/slide{i}.xml") for i in range(1, n + 1)]).encode()
        parts["ppt/slideMasters/slideMaster1.xml"] = master_xml().encode()
        parts["ppt/slideMasters/_rels/slideMaster1.xml.rels"] = rels_xml(
            [("rId1", RT + "slideLayout", "../slideLayouts/slideLayout1.xml"),
             ("rId2", RT + "theme", "../theme/theme1.xml")]).encode()
        parts["ppt/slideLayouts/slideLayout1.xml"] = layout_xml().encode()
        parts["ppt/slideLayouts/_rels/slideLayout1.xml.rels"] = rels_xml(
            [("rId1", RT + "slideMaster", "../slideMasters/slideMaster1.xml")]).encode()
        parts["ppt/theme/theme1.xml"] = THEME_XML.encode()
    for i, page in enumerate(pages, 1):
        parts[f"ppt/slides/slide{i}.xml"] = slide_xml(page, i, n, use_ph, slide_w, slide_h).encode()
        parts[f"ppt/slides/_rels/slide{i}.xml.rels"] = rels_xml(
            [("rId1", RT + "slideLayout", layout_target),
             ("rId2", RT + "notesSlide", f"../notesSlides/notesSlide{i}.xml")]).encode()
        parts[f"ppt/notesSlides/notesSlide{i}.xml"] = notes_xml(page).encode()
        parts[f"ppt/notesSlides/_rels/notesSlide{i}.xml.rels"] = rels_xml(
            [("rId1", RT + "slide", f"../slides/slide{i}.xml")]).encode()
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(parts):
            z.writestr(name, parts[name])
    return template_info

def verify_pptx(path, data):
    pages = data.get("pages") or []
    with zipfile.ZipFile(path) as z:
        bad = z.testzip()
        slides = sorted([x for x in z.namelist() if re.match(r"ppt/slides/slide\d+\.xml$", x)],
                        key=lambda x: int(re.search(r"(\d+)", x).group(1)))
        notes = [x for x in z.namelist() if re.match(r"ppt/notesSlides/notesSlide\d+\.xml$", x)]
        titles_found, bullets_found, footers_found, notes_found = [], [], [], []
        for i, s in enumerate(slides):
            root = ET.fromstring(z.read(s))
            texts = [t.text or "" for t in root.iter(f"{{{NS['a']}}}t")]
            joined = "\n".join(texts)
            pg = pages[i] if i < len(pages) else {}
            want = pg.get("title_claim") or pg.get("title") or ""
            titles_found.append(bool(want) and any(want in t for t in texts))
            bullets_found.append(all(str(b) in joined for b in (pg.get("bullets") or [])))
            ev = pg.get("evidence") or pg.get("figure_ref") or ""
            footers_found.append((not ev) or (str(ev) in joined))
            note_name = f"ppt/notesSlides/notesSlide{i + 1}.xml"
            if note_name in z.namelist():
                nroot = ET.fromstring(z.read(note_name))
                njoined = "\n".join(t.text or "" for t in nroot.iter(f"{{{NS['a']}}}t"))
                notes_found.append((not pg.get("notes")) or (str(pg["notes"]) in njoined))
            else:
                notes_found.append(False)
    return {"zip_ok": bad is None, "file_bytes": os.path.getsize(path),
            "slide_count": len(slides), "notes_count": len(notes),
            "expected_slides": len(pages), "slide_count_match": len(slides) == len(pages),
            "titles_present": titles_found, "all_titles_present": all(titles_found) if titles_found else False,
            "bullets_present": bullets_found, "all_bullets_present": all(bullets_found) if bullets_found else False,
            "evidence_footers_present": footers_found,
            "all_evidence_footers_present": all(footers_found) if footers_found else False,
            "notes_text_present": notes_found,
            "all_notes_text_present": all(notes_found) if notes_found else False}

def render_preview(pptx_path, outdir):
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        return {"render_status": "unavailable", "reason": "环境无 soffice/libreoffice，未渲染；HTML 为预览兜底"}
    try:
        r = subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", outdir, pptx_path],
                           capture_output=True, text=True, timeout=300)
        pdf = os.path.join(outdir, os.path.splitext(os.path.basename(pptx_path))[0] + ".pdf")
        if r.returncode != 0 or not os.path.exists(pdf) or os.path.getsize(pdf) == 0:
            return {"render_status": "failed", "stderr_tail": (r.stderr or r.stdout)[-500:]}
        out = {"render_status": "ok", "pdf": os.path.basename(pdf), "pdf_bytes": os.path.getsize(pdf)}
        pdftoppm = shutil.which("pdftoppm")
        if pdftoppm:
            prev_dir = os.path.join(outdir, "preview")
            os.makedirs(prev_dir, exist_ok=True)
            subprocess.run([pdftoppm, "-png", "-r", "80", pdf, os.path.join(prev_dir, "page")],
                           capture_output=True, text=True, timeout=300)
            pngs = sorted(f for f in os.listdir(prev_dir) if f.endswith(".png"))
            out["preview_pngs"] = [f"preview/{f}" for f in pngs]
            out["preview_page_count"] = len(pngs)
        return out
    except Exception as e:  # 渲染失败如实记录，不拖垮 PPTX 交付
        return {"render_status": "failed", "reason": str(e)[:300]}

def write_html(data, path):
    secs = []
    for i, p in enumerate(data.get("pages") or [], 1):
        bullets = "".join(f"<li>{html.escape(str(b))}</li>" for b in (p.get("bullets") or []))
        secs.append(f'<section class="slide"><h2>{i}. {html.escape(str(p.get("title_claim") or p.get("title") or ""))}</h2>'
                    f'<ul>{bullets}</ul><footer>证据：{html.escape(str(p.get("evidence") or ""))} '
                    f'{html.escape(str(p.get("source_locator") or ""))}</footer>'
                    f'<aside class="notes">{html.escape(str(p.get("notes") or ""))}</aside></section>')
    doc = ("<!DOCTYPE html><html lang=\"zh-CN\"><head><meta charset=\"utf-8\">"
           f"<title>{html.escape(str(data.get('paper_title') or '学术汇报'))}</title>"
           "<style>body{font-family:sans-serif}.slide{border:1px solid #999;margin:1em;padding:1em;"
           "aspect-ratio:16/9}.notes{color:#555;border-top:1px dashed #bbb}</style></head><body>"
           + "\n".join(secs) + "</body></html>\n")
    open(path, "w", encoding="utf-8").write(doc)

def write_evidence_map(data, outdir):
    rows = []
    for i, p in enumerate(data.get("pages") or [], 1):
        rows.append({"page": i, "title_claim": p.get("title_claim") or p.get("title") or "",
                     "evidence": p.get("evidence") or p.get("figure_ref") or "",
                     "source_locator": p.get("source_locator") or "",
                     "quote_or_value": p.get("quote_or_value") or "",
                     "figure_ref": p.get("figure_ref") or "",
                     "backup": bool(p.get("backup")),
                     "verification_status": ("anchored" if (p.get("evidence") or p.get("figure_ref"))
                                             and p.get("source_locator") and p.get("quote_or_value")
                                             else "partial"),
                     "minutes": p.get("minutes", ""), "notes_present": bool(p.get("notes"))})
    with open(os.path.join(outdir, "evidence_map.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) if rows else
                           ["page", "title_claim", "evidence", "source_locator", "quote_or_value",
                            "figure_ref", "backup", "verification_status", "minutes", "notes_present"])
        w.writeheader(); w.writerows(rows)
    md = ["# 页级证据映射", "",
          "| 页 | 主张标题 | 证据（图/表/段落） | 原文定位 | 原文数值片段 quote_or_value | 核验状态 | 分钟 | 备注 |",
          "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        md.append(f"| {r['page']} | {r['title_claim']} | {r['evidence']} | {r['source_locator']} | "
                  f"{r['quote_or_value']} | {r['verification_status']} | {r['minutes']} | "
                  f"{'有' if r['notes_present'] else '缺'} |")
    open(os.path.join(outdir, "evidence_map.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    return rows

NUM_RE = re.compile(r"\d+(?:\.\d+)?\s*(?:%|‰|倍|小时|分钟|天|年|mg|g|kg|mL|L|mol|K|℃|°C|nm|μm|mm|cm|m|s)?")

def validate_pages(data):
    """页级硬校验：版面阈值、证据锚定粒度、备注重复、数值回溯、时长与页数对账。
    返回 warnings 列表（不阻断生成，但必须进 manifest/result 并逐项处置）。"""
    pages = data.get("pages") or []
    warns = []
    def add(page, issue, detail=""):
        warns.append({"page": page, "issue": issue, "detail": detail})
    seen_titles = {}
    total_min = 0.0
    for i, pg in enumerate(pages, 1):
        title = str(pg.get("title_claim") or pg.get("title") or "")
        bullets = [str(b) for b in (pg.get("bullets") or [])]
        if not title: add(i, "missing_title")
        if len(title) > 30: add(i, "title_over_30_chars", f"{len(title)}字，须先缩主张句而非缩字号")
        if title in seen_titles: add(i, "duplicate_title", f"与第{seen_titles[title]}页标题相同")
        seen_titles.setdefault(title, i)
        if title.strip() in ("结果", "研究背景", "背景", "方法", "讨论", "结论", "引言", "局限"):
            add(i, "generic_title", "标题须是含方向/数值的结论句，不是章节名")
        if len(bullets) > 6: add(i, "bullets_over_6", f"{len(bullets)}条，细节移备注/备份页")
        for b in bullets:
            if len(b) > 40: add(i, "bullet_over_40_chars", b[:50])
        if not (pg.get("evidence") or pg.get("figure_ref")): add(i, "missing_evidence")
        if not pg.get("source_locator"): add(i, "missing_source_locator")
        notes = str(pg.get("notes") or "")
        if not notes: add(i, "missing_notes")
        for b in bullets:
            core = b.strip("• ·")
            if core and len(core) >= 8 and core in notes:
                add(i, "notes_duplicate_bullet", core[:50]); break
        try: total_min += float(pg.get("minutes") or 0)
        except (TypeError, ValueError): add(i, "minutes_not_numeric", str(pg.get("minutes")))
        if not pg.get("minutes"): add(i, "missing_minutes")
        # 数值回溯：标题/要点中的每个数值须能在 quote_or_value（原文数值片段）中找到
        quote = str(pg.get("quote_or_value") or "")
        shown = " ".join([title] + bullets)
        nums = [m.group(0).strip() for m in NUM_RE.finditer(shown)
                if any(ch.isdigit() for ch in m.group(0))]
        unverified = [x for x in nums if x.replace(" ", "") not in quote.replace(" ", "")]
        if unverified:
            add(i, "unverified_numbers", "页面数值未在 quote_or_value 原文片段中出现: " + ",".join(unverified[:8]))
        if pg.get("figure_ref") and pg.get("evidence") and str(pg["figure_ref"]) not in str(pg["evidence"]):
            add(i, "figure_ref_not_in_evidence", f"{pg['figure_ref']} vs {pg['evidence']}")
        # 图号对应：标题/要点提到的图/表编号必须锚定在本页 evidence/figure_ref；
        # pages.json 给了 known_figures（源论文图表清单）时，引用清单外编号即报错级警告。
        anchor = f"{pg.get('evidence') or ''} {pg.get('figure_ref') or ''}".replace(" ", "")
        mentioned = {m.replace(" ", "") for m in
                     re.findall(r"[图表]\s*\d+|Fig\.?\s*\d+|Table\s*\d+", shown)}
        unanchored = sorted(m for m in mentioned if m not in anchor)
        if unanchored:
            add(i, "figure_mentioned_not_anchored",
                "页面提到但未锚定到本页证据的图/表编号: " + ",".join(unanchored))
        known = data.get("known_figures")
        if known:
            known_set = {str(k).split()[0].replace(" ", "") for k in known}
            unknown = sorted(m for m in mentioned if m not in known_set)
            if unknown:
                add(i, "unknown_figure_ref",
                    "引用了源论文图表清单外的编号: " + ",".join(unknown))
    talk = data.get("talk_minutes")
    if talk and total_min and abs(total_min - float(talk)) / float(talk) > 0.10:
        add(0, "total_minutes_deviation_over_10pct", f"页分钟合计{round(total_min,2)} vs 目标{talk}")
    target = data.get("slide_count_target")
    main_n = sum(1 for pg in pages if not pg.get("backup"))
    if target and main_n != int(target):
        add(0, "slide_count_target_mismatch", f"主页面{main_n} != 固定页数{target}（备份页另计）")
    return warns

def verify_outputs(data, outdir):
    """产物一致性硬校验：HTML 页数/标题、evidence_map 行与 pages.json 逐页对账。"""
    pages = data.get("pages") or []
    checks = {}
    html_path = os.path.join(outdir, "slides.html")
    if os.path.exists(html_path) and os.path.getsize(html_path) > 0:
        doc = open(html_path, encoding="utf-8").read()
        checks["html_slide_count"] = doc.count('<section class="slide">')
        checks["html_slide_count_match"] = checks["html_slide_count"] == len(pages)
        checks["html_all_titles_present"] = all(
            html.escape(str(p.get("title_claim") or p.get("title") or "")) in doc for p in pages)
    else:
        checks.update(html_slide_count=0, html_slide_count_match=False,
                      html_all_titles_present=False)
    csv_path = os.path.join(outdir, "evidence_map.csv")
    if os.path.exists(csv_path) and os.path.getsize(csv_path) > 0:
        with open(csv_path, encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        checks["evidence_map_rows"] = len(rows)
        checks["evidence_map_match"] = (
            len(rows) == len(pages) and all(
                int(r["page"]) == i + 1
                and r["title_claim"] == str(p.get("title_claim") or p.get("title") or "")
                and r["figure_ref"] == str(p.get("figure_ref") or "")
                for i, (r, p) in enumerate(zip(rows, pages))))
    else:
        checks.update(evidence_map_rows=0, evidence_map_match=False)
    checks["all_match"] = bool(checks["html_slide_count_match"]
                               and checks["html_all_titles_present"]
                               and checks["evidence_map_match"])
    return checks

def check_result(data, outdir, result_path):
    """收尾门：result.json 字段齐全且与 manifest/PPTX/HTML/evidence_map 一致。
    返回 errors 列表，空即通过。"""
    errors = []
    try:
        result = json.load(open(result_path, encoding="utf-8"))
    except Exception as e:
        return [f"result.json 不可读: {e}"]
    for field in ("case_id", "result", "evidence", "status", "uncertainties", "artifacts", "log"):
        if field not in result:
            errors.append(f"result.json 缺字段 {field}")
    manifest_path = os.path.join(outdir, "deck_manifest.json")
    if not os.path.exists(manifest_path):
        return errors + ["deck_manifest.json 不存在，先运行 build_deck 生成"]
    manifest = json.load(open(manifest_path, encoding="utf-8"))
    pages = data.get("pages") or []
    slide_count = manifest.get("verification", {}).get("slide_count")
    if slide_count != len(pages):
        errors.append(f"manifest slide_count={slide_count} != pages.json 页数 {len(pages)}")
    if not manifest.get("output_consistency", {}).get("all_match"):
        errors.append("manifest output_consistency 未通过（HTML/evidence_map 与 pages.json 不一致）")
    res = result.get("result") or {}
    for key in ("page_count", "slide_count"):
        if key in res and res[key] != slide_count:
            errors.append(f"result.{key}={res[key]} != 实际幻灯片数 {slide_count}")
    if "evidence_coverage" in res and manifest.get("evidence_coverage") is not None:
        if abs(float(res["evidence_coverage"]) - float(manifest["evidence_coverage"])) > 1e-9:
            errors.append("result.evidence_coverage 与 manifest 不一致")
    render_status = (manifest.get("render") or {}).get("render_status")
    if "render_status" in res and render_status and res["render_status"] != render_status:
        errors.append(f"result.render_status={res['render_status']} != manifest {render_status}")
    artifacts = result.get("artifacts") or []
    artifact_names = {os.path.basename(str(a)) for a in artifacts}
    for name in ("presentation.pptx", "slides.html", "evidence_map.md",
                 "evidence_map.csv", "deck_manifest.json", "result.json"):
        if name not in artifact_names:
            errors.append(f"result.artifacts 缺 {name}")
        path = result_path if name == "result.json" else os.path.join(outdir, name)
        if not (os.path.exists(path) and os.path.getsize(path) > 0):
            errors.append(f"必交文件缺失或为空: {name}")
    ver = manifest.get("verification", {})
    if result.get("status") == "completed" and not (
            ver.get("zip_ok") and ver.get("slide_count_match") and ver.get("all_titles_present")):
        errors.append("PPTX 验证未全过（zip/页数/标题）时 status 不得为 completed")
    return errors

def build(data, outdir, template=None, render=False):
    os.makedirs(outdir, exist_ok=True)
    pptx_path = os.path.join(outdir, "presentation.pptx")
    template_info = build_pptx(data, pptx_path, template)
    write_html(data, os.path.join(outdir, "slides.html"))
    rows = write_evidence_map(data, outdir)
    manifest = {"paper_title": data.get("paper_title"), "audience": data.get("audience"),
                "talk_minutes": data.get("talk_minutes"),
                "slide_count_target": data.get("slide_count_target"),
                "template": template_info,
                "verification": verify_pptx(pptx_path, data),
                "evidence_coverage": (sum(1 for r in rows if r["evidence"]) / len(rows)) if rows else 0,
                "pages_without_evidence": [r["page"] for r in rows if not r["evidence"]],
                "pages_without_notes": [r["page"] for r in rows if not r["notes_present"]],
                "strict_evidence_coverage": (sum(1 for r in rows if r["verification_status"] == "anchored")
                                             / len(rows)) if rows else 0,
                "pages_partial_anchor": [r["page"] for r in rows if r["verification_status"] != "anchored"],
                "main_slide_count": sum(1 for r in rows if not r["backup"]),
                "backup_slide_count": sum(1 for r in rows if r["backup"]),
                "total_minutes": round(sum(float(r["minutes"] or 0) for r in rows
                                           if str(r["minutes"]).replace(".", "", 1).isdigit()), 2),
                "warnings": validate_pages(data),
                "output_consistency": verify_outputs(data, outdir),
                "artifacts": ["presentation.pptx", "slides.html", "evidence_map.csv", "evidence_map.md"]}
    if render:
        manifest["render"] = render_preview(pptx_path, outdir)
        if manifest["render"].get("pdf"):
            manifest["artifacts"].append(manifest["render"]["pdf"])
        manifest["artifacts"] += manifest["render"].get("preview_pngs", [])
    open(os.path.join(outdir, "deck_manifest.json"), "w", encoding="utf-8").write(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    manifest["artifacts"].append("deck_manifest.json")
    return manifest

def self_test():
    data = {"paper_title": "示例论文", "talk_minutes": 6, "slide_count_target": 3, "pages": [
        {"title_claim": "低温活性不足限制应用", "bullets": ["缺口：低温活性", "本工作：表面改性"],
         "evidence": "引言第1段", "source_locator": "p.1 引言", "notes": "先讲缺口再引出策略", "minutes": 2},
        {"title_claim": "转化率由41%提高到64%（n=3）", "bullets": ["图2曲线", "200小时衰减<5%"],
         "evidence": "图2", "figure_ref": "图2", "quote_or_value": "转化率由41%提高到64%（n=3），200小时衰减小于5%",
         "source_locator": "p.4 结果", "notes": "强调样本量与限定", "minutes": 2.5},
        {"title_claim": "结论与局限：水热稳定性未验证", "bullets": ["主结论", "局限与下一步"],
         "evidence": "讨论末段", "source_locator": "p.6 讨论", "notes": "主动讲局限", "minutes": 1.5}]}
    with tempfile.TemporaryDirectory() as td:
        m = build(data, td, render=True)
        v = m["verification"]
        assert v["zip_ok"] and v["slide_count"] == 3 and v["notes_count"] == 3 and v["all_titles_present"], v
        assert v["all_bullets_present"] and v["all_evidence_footers_present"] and v["all_notes_text_present"], v
        assert m["evidence_coverage"] == 1.0
        assert m["output_consistency"]["all_match"], m["output_consistency"]
        good_result = {"case_id": "self-test", "status": "completed",
                       "result": {"page_count": 3, "evidence_coverage": 1.0,
                                  "render_status": m.get("render", {}).get("render_status")},
                       "evidence": [], "uncertainties": [], "log": [],
                       "artifacts": ["presentation.pptx", "slides.html", "evidence_map.md",
                                     "evidence_map.csv", "deck_manifest.json", "result.json"]}
        rp = os.path.join(td, "result.json")
        open(rp, "w", encoding="utf-8").write(json.dumps(good_result, ensure_ascii=False))
        assert check_result(data, td, rp) == [], check_result(data, td, rp)
        good_result["result"]["page_count"] = 99
        open(rp, "w", encoding="utf-8").write(json.dumps(good_result, ensure_ascii=False))
        assert check_result(data, td, rp), "page_count 不一致应被 check_result 检出"
        # 模板模式：用刚生成的 deck 当模板，验证母版/版式继承与换页
        m2 = build(data, os.path.join(td, "t2"), template=os.path.join(td, "presentation.pptx"))
        assert m2["verification"]["slide_count"] == 3 and m2["template"]["master_layout_theme_preserved"]
        bad = {"talk_minutes": 5, "slide_count_target": 2, "pages": [
            {"title_claim": "x" * 31, "bullets": ["b"] * 7, "notes": "", "minutes": 9}]}
        issues = {w["issue"] for w in validate_pages(bad)}
        assert {"title_over_30_chars", "bullets_over_6", "missing_evidence",
                "missing_source_locator", "missing_notes",
                "total_minutes_deviation_over_10pct",
                "slide_count_target_mismatch"} <= issues, issues
        assert not [w for w in validate_pages(data) if w["issue"] == "unverified_numbers"
                    and w["page"] == 2], validate_pages(data)
        fig_bad = {"known_figures": ["图1", "图2"], "pages": [
            {"title_claim": "结果", "bullets": ["见图9曲线"], "evidence": "图2",
             "figure_ref": "图2", "source_locator": "p.4", "notes": "讲", "minutes": 1}]}
        fig_issues = {w["issue"] for w in validate_pages(fig_bad)}
        assert {"generic_title", "figure_mentioned_not_anchored", "unknown_figure_ref"} <= fig_issues, fig_issues
        print("OK build_deck self-test; render:", m.get("render", {}).get("render_status"),
              "preview_pages:", m.get("render", {}).get("preview_page_count"))

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?"); ap.add_argument("--outdir", default="/app/output")
    ap.add_argument("--template"); ap.add_argument("--render", action="store_true")
    ap.add_argument("--check-result", help="只校验 result.json 与既有产物一致性，不重新生成")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args()
    if a.self_test:
        self_test(); return 0
    if not a.input:
        ap.error("需要 pages.json 或 --self-test")
    data = json.load(open(a.input, encoding="utf-8"))
    if a.check_result:
        errors = check_result(data, a.outdir, a.check_result)
        print(json.dumps({"check_result_ok": not errors, "errors": errors},
                         ensure_ascii=False, indent=2))
        return 0 if not errors else 2
    print(json.dumps(build(data, a.outdir, a.template, a.render), ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    sys.exit(main())

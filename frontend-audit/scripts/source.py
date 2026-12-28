"""Static candidates. Does not execute HTML or attempt a browser cascade."""
from html.parser import HTMLParser
from pathlib import Path
import re


def rules(text):
    """Tokenize declaration boundaries outside comments, strings and functions."""
    frames = [(0, "", [])]
    buf, quote, depth, line, start = [], "", 0, 1, 1
    i = 0
    while i < len(text):
        ch = text[i]
        i += 1
        if ch == "\n":
            line += 1
        if ch == "\\" and i < len(text):
            buf.extend([ch, text[i]])
            line += int(text[i] == "\n")
            i += 1
            continue
        if quote:
            if ch == quote:
                quote = ""
        elif ch in ("'", '"'):
            quote = ch
        elif ch == "/" and text[i:i+1] == "*":
            end = text.find("*/", i+1)
            if end < 0:
                raise ValueError("unfinished CSS comment")
            line += text.count("\n", i, end+2)
            if buf:
                buf.append(" " + "\n" * text.count("\n", i, end+2))
            i = end + 2
            continue
        elif ch in "([":
            depth += 1
        elif ch in ")]":
            depth -= 1
        elif not depth and ch in "{};":
            token = "".join(buf).strip()
            buf.clear()
            if ch == "{":
                frames.append((start, token, []))
                continue
            prop, sep, value = token.partition(":")
            if sep and len(frames) > 1 and not token.startswith("@"):
                frames[-1][2].append((start, prop.strip().lower(),
                                      re.sub(r"\s*!\s*important\s*$", "", value.strip().lower())))
            if ch == "}":
                if len(frames) <= 1:
                    raise ValueError(f"unexpected closing brace L{line}")
                yield frames.pop()
            continue
        if not buf and ch.isspace():
            continue
        if not buf:
            start = line
        buf.append(ch)
    if len(frames) != 1 or depth or quote:
        raise ValueError("unfinished CSS rule, string or function")


class Markup(HTMLParser):
    def __init__(self, text):
        super().__init__()
        self.sheets, self.media = [], []
        self.in_style = False
        self.body = None
        self.feed(text)
        self.close()

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        line = self.getpos()[0]
        if tag == "style":
            self.in_style = True
        if a.get("style"):
            self.sheets.append((line, f"{tag}[inline]{{{a['style']}}}"))
        if tag in {"img", "iframe", "video"} and "hidden" not in a:
            self.media.append((line, tag, a))

    def handle_data(self, data):
        if self.in_style:
            self.sheets.append((self.getpos()[0], data))

    def handle_endtag(self, tag):
        if tag == "style":
            self.in_style = False
        if tag == "body" and self.body is None:
            self.body = self.getpos()


def preview(path, dest):
    if dest.resolve().parent != path.resolve().parent or dest.suffix.lower() not in {".html", ".htm"}:
        raise ValueError("write a new .html beside the original to preserve relative resources")
    text = path.read_bytes().decode("utf-8")
    body = Markup(text).body
    if not body:
        raise ValueError("no closing body tag. Load capture.js in the local dev page instead")
    line, col = body
    i = sum(map(len, text.split("\n")[:line-1])) + line - 1 + col
    js = Path(__file__).with_name("capture.js").read_text("utf8")
    with dest.open("xb") as f:
        f.write((text[:i] + "<script>\n" + js + "\n</script>" + text[i:]).encode())
    print(f"{dest}  Alt+Shift+L or LayoutAudit.download() after reproducing the issue")


def dimensions(d):
    def sized(k):
        return bool(d.get(k)) and d[k] not in {"initial", "auto", "unset", "inherit"}
    return (sized("aspect-ratio") or
            (sized("width") or sized("inline-size")) and (sized("height") or sized("block-size")))


def risks(d, step, tolerance):
    # Last declaration in this block only. Do not infer what wins across rules.
    props = {k: v for _, k, v in d}
    for line, k, v in d:
        if k in {"transition", "transition-property"} and v != "none":
            for target in v.split(","):
                names = re.findall(r"(?<![\w.-])[a-z][a-z-]*(?![\w-])", target)
                if not names or any(re.fullmatch(
                        r"all|(?:min-|max-)?(?:width|height|inline-size|block-size)|(?:margin|padding|inset)(?:-.+)?|"
                        r"top|bottom|left|right|font-size|line-height|(?:row-|column-)?gap|grid-template-.+", n)
                        for n in names) or all(n in {"ease", "linear", "ease-out", "ease-in", "ease-in-out",
                                                      "cubic-bezier", "steps"} for n in names):
                    yield line, f"motion {k}={v} can reflow. Narrow the property list"
                    break
        if k == "font-display" and v in {"swap", "auto", "block"}:
            yield line, f"font {v} compare fallback advances and line metrics"
        if k in {"width", "min-width", "inline-size"} and v == "100vw":
            yield line, "width 100vw check scrollbar and parent padding"
        if k == "align-items" and v == "center" and "flex" in props.get("display", ""):
            yield line, "row center check baseline if adjacent labels use different fonts"
        if k == "content-visibility" and v == "auto" and not any(
                p.startswith("contain-intrinsic-") for p in props):
            yield line, "size check space reserved for skipped content"
        if step and re.fullmatch(r"(?:(?:row-|column-)?gap|(?:padding|margin)(?:-.+)?)", k):
            for token in v.split():
                if re.fullmatch(r"-?[\d.]+px", token):
                    size = float(token[:-2])
                    if abs(size - step * round(size / step)) > tolerance:
                        yield line, f"spacing {k}={token} off requested {step:g}px step"


def analyze(paths, step, tolerance, group):
    sheets, media, reservations = [], [], set()
    for path in paths:
        text = path.read_text("utf-8-sig")
        if path.suffix.lower() == ".css":
            sheets.append((path, 1, text))
        else:
            doc = Markup(text)
            media.extend((path, *m) for m in doc.media)
            sheets.extend((path, *s) for s in doc.sheets)
    found = []
    for path, start, text in sheets:
        for _, selector, decl in rules(text):
            if dimensions({k: v for _, k, v in decl}):
                reservations.update(s.strip() for s in selector.split(","))
            for line, risk in risks(decl, step, tolerance):
                found.append((path, start+line-1, selector[:80], risk))
    for path, line, tag, attrs in media:
        inline = {k: v for _, _, decl in rules("x{" + (attrs.get("style") or "") + "}")
                  for _, k, v in decl}
        if dimensions(inline) or all(re.fullmatch(r"[1-9]\d*", attrs.get(k) or "") for k in ("width","height")):
            continue
        names = {tag}
        for suffix in ["#" + (attrs.get("id") or ""), *("." + c for c in (attrs.get("class") or "").split())]:
            names.update([suffix, tag + suffix])
        match = names & reservations
        hint = "check CSS reservation " + ", ".join(sorted(match)) if match else "verify dimensions or aspect-ratio"
        found.append((path,line,tag,f"missing intrinsic size, {hint}"))
    yield f"static candidates={len(found)} sheets={len(sheets)} media={len(media)} (no rendering)"
    if not group:
        for path,line,selector,risk in found:
            yield f"{path}:{line} {selector} {risk}"
        return
    grouped = {}
    for path,line,selector,risk in found:
        grouped.setdefault((path,risk),[]).append((line,selector))
    for (path,risk),rows in sorted(grouped.items(),key=lambda item:-len(item[1])):
        sample = ", ".join(f"{line} {sel}" for line,sel in rows[:3])
        yield f"{path}:{sample} x{len(rows)} {risk}"

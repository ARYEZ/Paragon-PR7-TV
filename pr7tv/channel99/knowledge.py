"""Page 7, knowledge: "PARAGON PROFESSOR" and "ARTICLE INFO" (Overlay.startKnowledgePage, fetchRandom*,
fetchWikipediaContent, parseWikipediaArticle, cleanWikipediaText, updateKnowledgeDisplay).

An article from the Kiwix server on the Unraid box (Wikipedia, book wikipedia_en_all_maxi_2025-08), from
Paragon TV's lists, in turn Wikipedia / Fun Facts / Trivia / Unsolved Mysteries each time the page comes
round: Wikipedia's without repeats until all have shown, the others at random. The title, the first
paragraphs as one run of plain ASCII text, and a picture (wide ones first, no icons or drawings).

Paragon TV asked for /content/<book>/<first letter>/<title>; kiwix-serve normally serves /content/<book>/A/
<title> or /content/<book>/<title>, so PR7-TV tries those when Paragon TV's address isn't found (the owner,
2026-12-08), and takes a relative picture address from where the article was actually served.
"""

import datetime as _dt
import html
import logging
import re
import urllib.parse
import urllib.request

from . import articles

log = logging.getLogger("pr7tv.channel99.knowledge")

SERVER = "http://10.0.0.39:8080"
BOOK = "wikipedia_en_all_maxi_2025-08"
BASE = SERVER + "/content/" + BOOK
ROTATION = ("wikipedia", "funfacts", "trivia", "mysteries")
SOURCES = {"wikipedia": ("Wikipedia", articles.WIKIPEDIA_ARTICLES),
           "funfacts": ("Fun Facts", articles.FUNFACTS_ARTICLES),
           "trivia": ("Trivia", articles.TRIVIA_ARTICLES),
           "mysteries": ("Unsolved Mysteries", articles.MYSTERIES_ARTICLES)}
NON_ASCII = re.compile(r"[^\x00-\x7f]")
REPLACEMENTS = {
    u"–": "-", u"—": "--", u"−": "-", u"‘": "'", u"’": "'", u"“": '"',
    u"”": '"', u"…": "...", u"•": "*", u" ": " ", u"°": " degrees", u"×": "x",
    u"÷": "/", u"é": "e", u"è": "e", u"ê": "e", u"ë": "e", u"à": "a",
    u"á": "a", u"â": "a", u"ä": "a", u"í": "i", u"ì": "i", u"î": "i",
    u"ï": "i", u"ó": "o", u"ò": "o", u"ô": "o", u"ö": "o", u"ú": "u",
    u"ù": "u", u"û": "u", u"ü": "u", u"ñ": "n", u"ç": "c", u"ý": "y",
    u"ÿ": "y",
}
SKIP = ("edit", "icon", "logo", "20px", "25px", "30px", "15px", "button", "magnify")
WIDE = ("landscape", "panorama", "wide", "view", "scene", "exterior")
TALL = ("portrait", "poster", "cover", "infobox")
FIELDS = ("PTV.Wikipedia.Title", "PTV.Wikipedia.Image", "PTV.Wikipedia.Text", "PTV.Wikipedia.WordCount",
          "PTV.Wikipedia.Categories", "PTV.Wikipedia.Date", "PTV.Knowledge.Source")


def clean(text):
    """cleanWikipediaText."""
    if not text:
        return text
    text = html.unescape(text)
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.DOTALL)
    text = re.sub(r"\.mw-parser-output[^{}]*\{[^{}]*\}", " ", text)
    text = re.sub(r"\[\d+\]", "", text)
    text = re.sub(r"\[note \d+\]", "", text)
    for pattern in (r"\[citation needed\]", r"\[clarification needed\]", r"\[edit\]"):
        text = re.sub(pattern, "", text, flags=re.IGNORECASE)
    for char, plain in REPLACEMENTS.items():
        text = text.replace(char, plain)
    text = NON_ASCII.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def addresses(title):
    """Paragon TV's address, then kiwix-serve's usual ones."""
    quoted = urllib.parse.quote(title, safe="_:(),'!-.~%")
    return ["%s/%s/%s" % (BASE, title[0].upper(), quoted), "%s/A/%s" % (BASE, quoted), "%s/%s" % (BASE, quoted)]


def picture(page, served):
    """The article's picture: wide-looking ones first, no icons, buttons or SVG drawings."""
    wide, other = [], []
    for src in re.findall(r'<img[^>]+src="([^"]+)"[^>]*>', page):
        lower = src.lower()
        if any(word in lower for word in SKIP) or ".svg" in lower:
            continue
        if any(word in lower for word in WIDE):
            wide.insert(0, src)
        elif any(word in lower for word in TALL):
            other.append(src)
        else:
            wide.append(src)
    for src in wide + other:
        if src.startswith("http"):
            return src
        if src.startswith("//"):
            return "http:" + src
        return urllib.parse.urljoin(served, src)
    return ""


def parse(page, title, served):
    """parseWikipediaArticle."""
    out = {"title": clean(urllib.parse.unquote(title).replace("_", " ")), "image": picture(page, served),
           "text": "", "categories": [], "word_count": 0}
    start = page.find("<p>")
    if start > 0:
        page = page[start:]
    page = re.sub(r"(?is)<style[^>]*>.*?</style>", " ", page)
    page = re.sub(r"(?is)<script[^>]*>.*?</script>", " ", page)
    paragraphs = []
    for paragraph in re.findall(r"<p>(.*?)</p>", page, re.DOTALL)[:15]:
        text = re.sub(r"<[^>]+>", "", paragraph)
        text = re.sub(r"\[\d+\]", "", text)
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) > 50:
            paragraphs.append(text)
    out["text"] = clean("\n\n".join(paragraphs))
    out["word_count"] = len(out["text"].split())
    out["categories"] = [clean(name) for name in re.findall(r'<a[^>]+title="Category:([^"]+)"', page)[:5]]
    return out


def _open(url):
    with urllib.request.urlopen(url, timeout=10) as response:
        return response.read().decode("utf-8", "replace"), response.geturl()


class Knowledge:
    gate = "PTV.ShowWikipedia"
    seconds = 120
    flag_after_fetch = True
    hidden = "false"

    def __init__(self, rng=None, get=_open, today=_dt.date.today):
        import random
        self.rng = rng or random.Random()
        self.get = get
        self.today = today
        self.turn = 0
        self.viewed = []
        self.everything = [title for titles in articles.WIKIPEDIA_ARTICLES.values() for title in titles]

    def article(self, title):
        """fetchWikipediaContent, with the fallback addresses."""
        for url in addresses(title):
            try:
                page, served = self.get(url)
            except Exception as error:             # noqa: BLE001 - the next address, else nothing
                log.info("knowledge: %s: %s", url, error)
                continue
            return parse(page, title, served or url)
        log.warning("knowledge: %s isn't on the Kiwix server", title)
        return None

    def fetch(self):
        source = ROTATION[self.turn % len(ROTATION)]
        self.turn += 1
        name, lists = SOURCES[source]
        if source == "wikipedia":
            if len(self.viewed) >= len(self.everything):
                self.viewed = []
            seen = set(self.viewed)
            title = self.rng.choice([t for t in self.everything if t not in seen])
        else:
            title = self.rng.choice([t for titles in lists.values() for t in titles])
        found = self.article(title)
        if found is None:
            return None
        if source == "wikipedia":
            self.viewed.append(title)
        found["source"] = name
        return found

    def props(self, data):
        """updateKnowledgeDisplay."""
        if not data:
            return {}
        return {"PTV.Knowledge.Source": data["source"], "PTV.Wikipedia.Title": data["title"],
                "PTV.Wikipedia.Image": data["image"] or "DefaultVideo.png", "PTV.Wikipedia.Text": data["text"],
                "PTV.Wikipedia.WordCount": "%d words" % data["word_count"],
                "PTV.Wikipedia.Categories": ", ".join(data["categories"][:3]) or "General",
                "PTV.Wikipedia.Date": self.today().strftime("%B %Y")}

    @staticmethod
    def blank():
        return {name: "" for name in FIELDS}

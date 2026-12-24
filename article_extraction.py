"""Web and local HTML article extraction with structure and image repair."""

from __future__ import annotations

import base64
import re
from dataclasses import dataclass, field
from html import escape as html_escape
from html import unescape as html_unescape
from pathlib import Path
from typing import Literal
from urllib.parse import parse_qs, unquote, urljoin, urlparse

from article_link import defuddle_url_for


_SKIP_IMAGE = re.compile(r"(placeholder|tracking|pixel|spacer|\.svg)", re.IGNORECASE)
_BROWSER_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def _requests_module():
    import requests

    return requests


def _trafilatura_module():
    import trafilatura

    return trafilatura


def _lxml_html_module():
    from lxml import html as lhtml

    return lhtml


def _lxml_etree_module():
    from lxml import etree as letree

    return letree


@dataclass
class KindleHtmlArticle:
    """An extracted Kindle article delivered as HTML."""

    title: str
    author: str = ""
    html_content: str = ""
    delivery_format: Literal["html"] = field(init=False, default="html")


@dataclass
class KindleEpubArticle:
    """An extracted Kindle article whose Markdown source must be converted to EPUB."""

    title: str
    author: str = ""
    markdown_content: str = ""
    delivery_format: Literal["epub"] = field(init=False, default="epub")


# A delivery-ready article is exactly one HTML or EPUB state.
KindleExtractedArticle = KindleHtmlArticle | KindleEpubArticle


def _pick_srcset_url(srcset: str) -> str:
    best_url, best_w = "", 0
    for entry in srcset.split(","):
        parts = entry.strip().split()
        if not parts:
            continue
        url = parts[0]
        w = 0
        if len(parts) > 1 and parts[1].endswith("w"):
            try:
                w = int(parts[1][:-1])
            except ValueError:
                pass
        if w > best_w or not best_url:
            best_w, best_url = w, url
    return best_url


def _strip_webp(url: str) -> str:
    if url.lower().endswith(".webp"):
        base = url[:-5]
        if re.search(r"\.(jpe?g|png|gif)$", base, re.IGNORECASE):
            return base
    return url


def _count_html_tags(content: str, tag: str) -> int:
    return len(re.findall(rf"<{tag}\b", content, re.IGNORECASE))


def _unwrap_next_image(url: str) -> str:
    if "/_next/image" in url:
        params = parse_qs(urlparse(url).query)
        if "url" in params:
            return unquote(params["url"][0])
    return url


def _article_image_url(src: str, srcset: str, base_url: str) -> str:
    """Return the absolute URL of an article image, or "" when it is not usable."""
    srcset = srcset.strip()
    src = _pick_srcset_url(srcset) if srcset else src.strip()
    if not src or src.startswith("data:"):
        return ""
    url = _strip_webp(_unwrap_next_image(urljoin(base_url, src)))
    if not url.startswith(("http://", "https://")) or _SKIP_IMAGE.search(url):
        return ""
    return url


def _image_tag(src: str, alt: str = "") -> str:
    # _IMAGE_TAG relies on this exact form, with ">" and quotes escaped.
    return f'<img src="{html_escape(src)}" alt="{html_escape(alt)}"/>'


_IMAGE_TAG = re.compile(r'<img src="([^"]*)" alt="([^"]*)"/>')


def _select_preserved_article_content_node(raw_html: str):
    lhtml = _lxml_html_module()
    tree = lhtml.fromstring(raw_html)
    class_matchers = [
        "w-richtext",
        "richtext",
        "rich-text",
        "article-body",
        "article-content",
        "post-content",
        "entry-content",
        "content-body",
        "prose",
    ]
    candidates = []
    seen = set()

    xpaths = [".//article", ".//main"]
    xpaths.extend(
        [
            (
                ".//*[contains("
                'concat(" ", normalize-space(@class), " "),'
                f' " {class_name} "'
                ")]"
            )
            for class_name in class_matchers
        ]
    )

    for xpath in xpaths:
        for node in tree.xpath(xpath):
            node_id = id(node)
            if node_id in seen:
                continue
            seen.add(node_id)
            text = " ".join(node.itertext()).strip()
            if len(text) < 400:
                continue
            score = len(text)
            score += len(node.xpath(".//p")) * 150
            score += len(node.xpath(".//li")) * 220
            score += len(node.xpath(".//img")) * 200
            score += len(node.xpath(".//h1|.//h2|.//h3")) * 120
            candidates.append((score, node))

    if candidates:
        candidates.sort(key=lambda item: item[0], reverse=True)
        return candidates[0][1]
    return tree.find(".//article") or tree.find(".//main")


def _inline_to_html(node, base_url: str) -> str:
    parts = [html_escape(node.text or "")]
    for child in node:
        parts.append(_node_to_html(child, base_url))
    return "".join(parts)


def _node_to_html(node, base_url: str) -> str:
    tag = (node.tag or "").lower() if isinstance(node.tag, str) else ""
    tail = html_escape(node.tail or "")

    if not tag:
        return tail
    if tag in {"div", "section", "article", "main"}:
        return _inline_to_html(node, base_url) + tail
    if tag in {"h1", "h2", "h3", "h4", "h5", "h6"}:
        return f"<{tag}>{_inline_to_html(node, base_url)}</{tag}>\n" + tail
    if tag == "p":
        return f"<p>{_inline_to_html(node, base_url)}</p>\n" + tail
    if tag == "blockquote":
        return f"<blockquote>{_inline_to_html(node, base_url)}</blockquote>\n" + tail
    if tag == "pre":
        text = html_escape("".join(node.itertext()))
        return f"<pre><code>{text}</code></pre>\n" + tail
    if tag == "code":
        return f"<code>{_inline_to_html(node, base_url)}</code>{tail}"
    if tag == "ul":
        items = "".join(
            _node_to_html(child, base_url)
            for child in node
            if getattr(child, "tag", None) == "li"
        )
        return f"<ul>{items}</ul>\n" + tail
    if tag == "ol":
        items = "".join(
            _node_to_html(child, base_url)
            for child in node
            if getattr(child, "tag", None) == "li"
        )
        return f"<ol>{items}</ol>\n" + tail
    if tag == "li":
        content = _inline_to_html(node, base_url).strip()
        return f"<li>{content}</li>\n" + tail if content else tail
    if tag in {"strong", "b"}:
        return f"<strong>{_inline_to_html(node, base_url)}</strong>{tail}"
    if tag in {"em", "i"}:
        return f"<em>{_inline_to_html(node, base_url)}</em>{tail}"
    if tag == "a":
        href = node.get("href", "").strip()
        if href:
            href = html_escape(urljoin(base_url, href), quote=True)
            return f'<a href="{href}">{_inline_to_html(node, base_url)}</a>{tail}'
        return _inline_to_html(node, base_url) + tail
    if tag == "br":
        return "<br/>\n" + tail
    if tag == "figure":
        inner = "".join(_node_to_html(child, base_url) for child in node)
        return f"<figure>{inner}</figure>\n" + tail if inner.strip() else tail
    if tag == "figcaption":
        return f"<figcaption>{_inline_to_html(node, base_url)}</figcaption>\n" + tail
    if tag == "img":
        url = _article_image_url(node.get("src", ""), node.get("srcset", ""), base_url)
        return (_image_tag(url, node.get("alt", "")) if url else "") + tail
    if tag == "hr":
        return "<hr/>\n" + tail
    return _inline_to_html(node, base_url) + tail


def _preserved_article_html(raw_html: str, base_url: str) -> str:
    """Convert the page's own article markup, keeping its lists and images."""
    node = _select_preserved_article_content_node(raw_html)
    if node is None:
        return ""
    return "".join(_node_to_html(child, base_url) for child in node).strip()


def _should_use_preserved_article_html(
    extracted_html: str, raw_html_content: str
) -> bool:
    """Return whether preserved HTML restores lists or images lost during extraction."""
    if not raw_html_content:
        return False
    extracted_text = re.sub(r"<[^>]+>", "", extracted_html or "")
    raw_text = re.sub(r"<[^>]+>", "", raw_html_content)
    if len(raw_text.strip()) < max(500, int(len(extracted_text.strip()) * 0.7)):
        return False
    extracted_has_lists = any(
        _count_html_tags(extracted_html, tag) for tag in ("ul", "ol", "li")
    )
    raw_has_lists = any(
        _count_html_tags(raw_html_content, tag) for tag in ("ul", "ol", "li")
    )
    extracted_has_images = _count_html_tags(extracted_html, "img") > 0
    raw_has_images = _count_html_tags(raw_html_content, "img") > 0
    return (raw_has_lists and not extracted_has_lists) or (
        raw_has_images and not extracted_has_images
    )


def _xml_to_html(xml_str: str, base_url: str) -> str:
    letree = _lxml_etree_module()
    try:
        root = letree.fromstring(xml_str.encode())
    except letree.XMLSyntaxError:
        return ""

    def convert(el) -> str:
        tag = el.tag
        text = html_escape(el.text or "")
        tail = html_escape(el.tail or "")
        children = "".join(convert(c) for c in el)
        inner = text + children

        if tag in ("doc", "main", "comments", "header", "footer"):
            return inner + tail
        if tag == "head":
            level = el.get("rend", "h2")
            if level not in ("h1", "h2", "h3", "h4", "h5", "h6"):
                level = "h2"
            return f"<{level}>{inner}</{level}>\n{tail}"
        if tag == "p":
            return f"<p>{inner}</p>\n{tail}"
        if tag == "list":
            list_tag = "ol" if el.get("rend") == "ol" else "ul"
            return f"<{list_tag}>{inner}</{list_tag}>\n{tail}"
        if tag == "item":
            return f"<li>{inner}</li>\n{tail}"
        if tag in ("quote", "abstract"):
            return f"<blockquote>{inner}</blockquote>\n{tail}"
        if tag == "code":
            return f"<pre><code>{inner}</code></pre>\n{tail}"
        if tag == "hi":
            rend = el.get("rend", "")
            if "bold" in rend:
                return f"<strong>{inner}</strong>{tail}"
            if "italic" in rend:
                return f"<em>{inner}</em>{tail}"
            return inner + tail
        if tag == "graphic":
            url = _article_image_url(el.get("src", ""), "", base_url)
            return f"<figure>{_image_tag(url)}</figure>\n{tail}" if url else tail
        return inner + tail

    return convert(root)


def _fetch_image_data_uri(url: str) -> str | None:
    """Download an image as a data URI, or return None when Kindle cannot use it."""
    try:
        response = _requests_module().get(url, timeout=10, headers=_BROWSER_HEADERS)
        response.raise_for_status()
    except Exception:
        return None
    content_type = response.headers.get("Content-Type", "image/jpeg")
    mime_type = content_type.split(";")[0].strip()
    if not mime_type.startswith("image/") or mime_type == "image/webp":
        return None
    encoded = base64.b64encode(response.content).decode("ascii")
    return f"data:{mime_type};base64,{encoded}"


def _embed_images(content: str) -> str:
    """Embed images where they appear, leaving any that fail as remote images."""
    count = 0

    def embed(match: re.Match) -> str:
        nonlocal count
        data_uri = _fetch_image_data_uri(html_unescape(match.group(1)))
        if data_uri is None:
            return match.group(0)
        count += 1
        return _image_tag(data_uri, html_unescape(match.group(2)))

    content = _IMAGE_TAG.sub(embed, content)
    if count:
        print(f"  Embedded {count} image(s) in position")
    return content


def _prepend_page_images(content: str, raw_html: str, base_url: str) -> str:
    """Embed the page's images above content that has lost their positions."""
    tree = _lxml_html_module().fromstring(raw_html)
    containers = tree.xpath(".//article") or tree.xpath(".//main") or [tree]
    urls = dict.fromkeys(
        _article_image_url(node.get("src", ""), node.get("srcset", ""), base_url)
        for node in containers[0].iter("img")
    )
    data_uris = [_fetch_image_data_uri(url) for url in urls if url]
    figures = [f"<figure>{_image_tag(uri)}</figure>\n" for uri in data_uris if uri]
    if figures:
        print(f"  Embedded {len(figures)} image(s) (prepended)")
    return "".join(figures) + content


def _remove_images(content: str) -> str:
    return re.sub(r"<figure>\s*</figure>\n?", "", _IMAGE_TAG.sub("", content))


def _article_source_domain(url: str) -> str:
    """Return a source hostname without its leading www prefix."""
    host = urlparse(url).netloc.lower()
    if host.startswith("www."):
        host = host[4:]
    return host


def _clean_author(value) -> str:
    if not value:
        return ""
    if isinstance(value, (list, tuple)):
        value = ", ".join(str(item).strip() for item in value if str(item).strip())
    elif not isinstance(value, str):
        return ""
    return re.sub(r"\s+", " ", value).strip()


def _fetch_raw_html(url: str) -> str:
    # Use one HTTP client: Trafilatura's downloader can misdecode zstd as HTML.
    requests = _requests_module()
    response = requests.get(url, timeout=15, headers=_BROWSER_HEADERS)
    response.raise_for_status()
    if "charset" not in response.headers.get("Content-Type", "").lower():
        # Requests would assume ISO-8859-1 and garble UTF-8 pages.
        response.encoding = _detect_page_encoding(response)
    return response.text


def _detect_page_encoding(response) -> str | None:
    declared = re.search(
        rb"<meta[^>]+charset\s*=\s*[\"']?\s*([\w-]+)",
        response.content[:4096],
        re.IGNORECASE,
    )
    if declared:
        return declared.group(1).decode("ascii", errors="replace")
    try:
        response.content.decode("utf-8")
        return "utf-8"
    except UnicodeDecodeError:
        return response.apparent_encoding


def _defuddle_failure(response) -> str | None:
    """Describe why a Defuddle response is not an article, or return None."""
    try:
        data = response.json()
    except ValueError:
        data = None
    # An error body can arrive with a success status and an article content type.
    if isinstance(data, dict) and data.get("error"):
        return f"defuddle.md error: {data['error']}"
    if not response.ok:
        return f"defuddle.md returned HTTP {response.status_code}"
    content_type = response.headers.get("Content-Type", "")
    if not content_type.startswith("text/markdown"):
        return f"defuddle.md returned unexpected content-type: {content_type}"
    return None


class KindleArticleExtractor:
    """Prepare web URLs and local HTML as delivery-ready Kindle articles."""

    def prepare_url_for_kindle(
        self, url: str, *, include_images: bool = True
    ) -> KindleExtractedArticle:
        """Extract a URL, routing X links through Defuddle for EPUB delivery."""
        defuddle_url = defuddle_url_for(url)
        if defuddle_url:
            return self._extract_defuddle(defuddle_url)
        return self._extract_url(url, include_images=include_images)

    def prepare_local_html_for_kindle(
        self, path: str, *, title_override: str | None = None
    ) -> KindleHtmlArticle:
        """Read a local HTML fragment into a delivery-ready Kindle HTML article."""
        return self._read_html_file(path, title_override=title_override)

    def _extract_url(
        self, url: str, *, include_images: bool = True
    ) -> KindleHtmlArticle:
        trafilatura = _trafilatura_module()
        raw_html = _fetch_raw_html(url)

        metadata = trafilatura.extract_metadata(raw_html, default_url=url)
        title = metadata.title if metadata else None
        author = _clean_author(
            getattr(metadata, "author", "")
        ) or _article_source_domain(url)
        if not title:
            match = re.search(r"<title[^>]*>([^<]+)</title>", raw_html, re.IGNORECASE)
            title = match.group(1).strip() if match else "Article"

        content = ""
        if include_images:
            xml = trafilatura.extract(
                raw_html,
                output_format="xml",
                include_images=True,
                include_links=False,
                url=url,
            )
            content = _xml_to_html(xml, url) if xml else ""
        images_in_position = bool(content.strip())
        if not images_in_position:
            content = trafilatura.extract(
                raw_html,
                output_format="html",
                include_images=False,
                include_links=False,
                url=url,
            )
        if not content:
            raise ValueError("Could not extract article content from page.")

        preserved = _preserved_article_html(raw_html, url)
        if not include_images:
            preserved = _remove_images(preserved)
        if _should_use_preserved_article_html(content, preserved):
            content = preserved
            images_in_position = True

        if include_images:
            print("Embedding images...")
            if images_in_position:
                content = _embed_images(content)
            else:
                content = _prepend_page_images(content, raw_html, url)

        return KindleHtmlArticle(title=title, author=author, html_content=content)

    def _extract_defuddle(self, url: str) -> KindleEpubArticle:
        requests = _requests_module()
        resp = requests.get(url, timeout=20, headers=_BROWSER_HEADERS)
        failure = _defuddle_failure(resp)
        if failure:
            raise ValueError(failure)

        full_markdown = resp.text
        frontmatter = ""
        parts = full_markdown.split("\n---\n", 2)
        if len(parts) >= 2 and parts[0].startswith("---"):
            frontmatter = parts[0][3:]

        def field(key: str) -> str:
            match = re.search(rf'^{key}:\s*"?(.*?)"?\s*$', frontmatter, re.MULTILINE)
            return match.group(1).strip() if match else ""

        title = field("title") or "Article"
        author = _clean_author(field("author"))
        original_url = field("source")
        if not original_url:
            prefix = "https://defuddle.md/"
            path = url[len(prefix) :]
            original_url = "https://" + path if "." in path else url

        return KindleEpubArticle(
            title=title,
            author=author or _article_source_domain(original_url),
            markdown_content=full_markdown,
        )

    def _read_html_file(
        self, path: str, *, title_override: str | None = None
    ) -> KindleHtmlArticle:
        content = Path(path).read_text(encoding="utf-8").strip()
        if title_override:
            title = title_override
        else:
            match = re.search(
                r"<h1[^>]*>(.*?)</h1>", content, re.IGNORECASE | re.DOTALL
            )
            title = (
                re.sub(r"<[^>]+>", "", match.group(1)).strip() if match else "Article"
            )
        return KindleHtmlArticle(title=title, html_content=content)

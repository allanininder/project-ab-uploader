"""Validate the final platform fields, including the episode prefix and line breaks."""
import re
import unicodedata


def social_text(episode):
    number = int(episode["episode"])
    title = episode["title"].strip()
    match = re.match(r"^(\d+)\s*[｜|]\s*", title)
    if match and int(match[1]) == number:
        title = title[match.end():].strip()
    return f"{number:03}｜{title}\n\n{episode['caption'].strip()}"


def x_budget(text):
    # An upper bound: never undercount multi-code-point emoji or shorten long URLs locally.
    text = unicodedata.normalize("NFC", text)
    def weight(ch):
        n = ord(ch)
        return 1 if n <= 0x10ff or 0x2000 <= n <= 0x200d or 0x2010 <= n <= 0x201f or 0x2032 <= n <= 0x2037 else 2
    total = sum(map(weight, text))
    # Short links can expand to 23. Count the host alone here so adjacent punctuation
    # or text that X excludes from a URL cannot cause an underestimate.
    for host in re.finditer(r"(?:[\w-]+[.。．])+[\w-]+", text):
        total += max(0, 23 - sum(map(weight, host[0])))
    return total


def validate(episode, site):
    title, body = episode["title"], episode["caption"]
    if not title.strip() or not body.strip():
        raise ValueError("缺少標題或文案")
    def utf16(text):
        return len(text.encode("utf-16-le")) // 2
    def check(field, size, limit):
        if size > limit:
            raise ValueError(f"{site} {field}超限（{size}/{limit}），請縮短後再送出")
    if site in ("YouTube","Facebook"):
        # Use the same conservative project budgets for the two direct adapters.
        check("標題", utf16(title), 100)
        check("說明位元組數", len(body.encode("utf8")), 5000)
    else:
        post = social_text(episode)
        if site == "X":
            check("貼文加權字數", x_budget(post), 280)
        elif site in ("Instagram","TikTok"):
            check("完整文案", utf16(post), 2200)

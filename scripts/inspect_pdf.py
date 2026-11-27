"""Show what pdfplumber sees in a PDF's text layer, so the parser is designed from real data.

    .venv/bin/python scripts/inspect_pdf.py samples/sample_1_digital.pdf           # extract_text()
    .venv/bin/python scripts/inspect_pdf.py samples/sample_1_digital.pdf --words   # words with x positions

--words prints one row per text line: the line's top (y, in PDF points from the top of the page) and each
word as text@x0-x1, so column positions can be read off. Both modes end with a summary of the non-ASCII
characters (with their Unicode names) and the fonts used, which is where a garbled text layer shows itself.
"""
import argparse
import unicodedata
from collections import Counter

import pdfplumber

SAME_LINE = 3  # words whose tops differ by at most this many points are on the same line


def word_lines(page) -> list[tuple[float, list[dict]]]:
    """Group the page's words into lines by their vertical position, left to right within a line."""
    lines: list[tuple[float, list[dict]]] = []
    for word in sorted(page.extract_words(), key=lambda w: (w["top"], w["x0"])):
        if lines and abs(word["top"] - lines[-1][0]) <= SAME_LINE:
            lines[-1][1].append(word)
        else:
            lines.append((word["top"], [word]))
    return [(top, sorted(words, key=lambda w: w["x0"])) for top, words in lines]


def summary(page) -> None:
    chars = page.chars
    unusual = Counter(c["text"] for c in chars if not c["text"].isascii())
    print(f"   {len(chars)} characters, {sum(1 for c in chars if c['text'].isascii())} of them ASCII")
    for char, count in unusual.most_common(12):
        print(f"   non-ASCII {char!r} U+{ord(char):04X} {unicodedata.name(char, '?')} x{count}")
    if len(unusual) > 12:
        print(f"   ... and {len(unusual) - 12} more distinct non-ASCII characters")
    for font, count in Counter(c["fontname"] for c in chars).most_common():
        print(f"   font {font} x{count}")
    for image in page.images:  # a page-sized picture usually means a scan (or a page drawn as an image)
        covered = (image["x1"] - image["x0"]) * (image["bottom"] - image["top"]) / (page.width * page.height)
        print(f"   image {image['srcsize'][0]}x{image['srcsize'][1]} px covering {covered:.0%} of the page")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pdf")
    parser.add_argument("--words", action="store_true", help="print words with their x positions")
    args = parser.parse_args()

    with pdfplumber.open(args.pdf) as pdf:
        print(f"== {args.pdf}: {len(pdf.pages)} page(s)")
        for number, page in enumerate(pdf.pages, start=1):
            print(f"-- page {number} ({page.width:.0f} x {page.height:.0f} pt)")
            if args.words:
                for top, words in word_lines(page):
                    print(f"top={top:6.1f} | " + "  ".join(f"{w['text']}@{w['x0']:.0f}-{w['x1']:.0f}" for w in words))
            else:
                print(page.extract_text() or "")
            print("-- summary")
            summary(page)


if __name__ == "__main__":
    main()

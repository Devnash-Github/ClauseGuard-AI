"""Splits extracted text into top-level clauses using numbering and heading patterns."""
import re

from app.schemas.workflow import Clause, TextBlock

# "3. Limitation of Liability", "Section 3 - Limitation of Liability", "ARTICLE 3: ..."
_HEADING = re.compile(
    r"^(?:(?:section|clause|article)\s+)?(\d{1,2})\s*[.):–-]?\s+([A-Z][A-Za-z ,&/'’()-]{2,80}?)\s*[.:]?$",
    re.IGNORECASE,
)
# "3. Limitation of Liability. The total liability ..."
_INLINE_HEADING = re.compile(
    r"^(?:(?:section|clause|article)\s+)?(\d{1,2})[.):]\s+([A-Z][A-Za-z ,&/'’-]{2,60})[.:]\s+(\S.*)$",
    re.DOTALL,
)
_CLOSING = re.compile(r"^(in witness whereof|signatures?\b|signed by|the parties have (caused|executed))", re.I)


def _numbered_heading(text: str, expected: int) -> tuple[str, str] | None:
    """Returns (heading, body on the same line). Numbers must run in sequence, so
    numbered lists inside a clause are not mistaken for new clauses."""
    if (m := _HEADING.match(text)) and int(m[1]) == expected:
        return m[2].strip(), ""
    if (m := _INLINE_HEADING.match(text)) and int(m[1]) == expected:
        return m[2].strip(), m[3].strip()
    return None


def build_clauses(
    blocks: list[TextBlock], starts: list[tuple[int, str, str]], numbered: bool = True
) -> list[Clause]:
    """`starts` holds (block index, heading, same-line body) for each clause."""
    clauses = []
    for position, (index, heading, inline) in enumerate(starts):
        end = starts[position + 1][0] if position + 1 < len(starts) else len(blocks)
        body = blocks[index + 1 : end]
        for offset, block in enumerate(body):
            if _CLOSING.match(block.text):
                body = body[:offset]
                break
        parts = [inline] if inline else []
        parts += [block.text for block in body]
        pages = [b.page for b in [blocks[index], *body] if b.page]
        clauses.append(
            Clause(
                clause_ref=f"C{position + 1}",
                number=str(position + 1) if numbered else None,
                heading=heading,
                text="\n".join(parts) or blocks[index].text,
                page_start=min(pages) if pages else None,
                page_end=max(pages) if pages else None,
                paragraph_start=blocks[index].paragraph,
            )
        )
    return clauses


def segment(blocks: list[TextBlock]) -> list[Clause]:
    """Returns an empty list when the structure is unclear."""
    starts = []
    for index, block in enumerate(blocks):
        if found := _numbered_heading(block.text, len(starts) + 1):
            starts.append((index, *found))
    if len(starts) >= 2:
        return build_clauses(blocks, starts)

    # Word documents often number headings automatically, so the digits are not in the text.
    styled = [(i, b.text, "") for i, b in enumerate(blocks) if b.is_heading]
    if len(styled) >= 2:
        # A leading heading with no body is the document title.
        if styled[1][0] == styled[0][0] + 1:
            styled = styled[1:]
        return build_clauses(blocks, styled, numbered=False)
    return []

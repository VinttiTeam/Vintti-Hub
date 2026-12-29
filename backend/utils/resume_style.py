"""Estilo directo para el CV con IA: sin "extremely", sin autoelogio, sin relleno.

Queja de la owner (2026-12-29): el CV decía "extremely efficient in…" y se notaba que lo
había escrito una IA. Tres capas:

1. `PLAIN_STYLE_RULES`: el bloque de prompt, uno solo para la generación y los editores ✨.
2. `style_issues()`: detecta lo que igual se coló, para la pasada de reparación.
3. `scrub_puffery()`: última red, sin modelo. Sólo borra lo que se puede sacar sin romper la
   oración; lo demás ("efficient in…", ", ensuring…") necesita reescribirse y lo hace el modelo.
"""
from __future__ import annotations

import html
import re
from typing import Any, Dict, List

PLAIN_STYLE_RULES = """
*** PLAIN STYLE - SAY WHAT THE PERSON DID, NOT HOW GOOD THEY ARE AT IT ***
Clients spot AI-written, inflated CVs immediately and stop trusting them. Write the way a
busy recruiter would: short, concrete, no selling.
  * NO INTENSIFIERS: extremely, highly, exceptionally, incredibly, remarkably, truly, vastly,
    deeply, seamlessly, meticulously. Delete them.
  * NO SELF-RATINGS: "efficient in", "skilled in/at", "adept at", "proficient in", "expert
    in", "excels at", "strong ability to", "proven", "seasoned", "accomplished",
    "results-driven", "passionate", "detail-oriented". State the work instead.
  * NO INVENTED PURPOSE TAILS. Do not end a sentence with ", ensuring accuracy", ", driving
    growth", ", enhancing efficiency", ", fostering collaboration" or "to ensure seamless
    operations". End at the last fact. A concrete result the source states ("cut the close
    from 10 to 6 days") is a fact: keep it.
  * PLAIN VERBS: used (not leveraged/utilized), led (not spearheaded), ran, built, prepared,
    reconciled. No "robust", "cutting-edge", "world-class", "comprehensive", "seamless".
  * No pairs of near-synonyms ("accurate and precise", "streamline and optimize").
  * DELETE TEST: if a word can go without losing a fact, it goes. Never delete a tool, a
    number, a client, a cadence or a deliverable: those ARE the facts.
  * This applies even when the candidate's own CV or LinkedIn uses these phrases: keep the
    fact, drop the packaging. Only exception: wording the recruiter explicitly dictated.
  BAD:  "Extremely efficient in managing accounts payable, leveraging QuickBooks to ensure
         seamless financial operations for 12 US clients."
  GOOD: "Manages accounts payable in QuickBooks for 12 US clients."
"""

# Para los editores por sección: ahí manda "no tocar lo que no se pidió".
EDITOR_STYLE_SCOPE = """
The PLAIN STYLE rules above apply to every sentence you write or change. Sentences the
recruiter did not ask about stay as they are.
"""

_INTENSIFIER = (r"(?:extremely|highly|exceptionally|incredibly|remarkably|exceedingly|"
                r"immensely|tremendously|truly|vastly)")

# "scored highly on…" no es un intensificador de adjetivo: sin una palabra propia atrás no se toca.
_SCRUB_INTENSIFIER = re.compile(
    r"\b(?:(?P<article>an?)\s+)?(?P<word>" + _INTENSIFIER + r")(?:\s+|-)"
    r"(?P<next>(?!(?:and|or|in|on|at|by|of|for|to|with|from|as|than)\b)[a-z][\w-]*)",
    re.IGNORECASE,
)

_FILLER_PATTERNS = [
    # (patrón, reemplazo). Conservan la sustancia que viene después del relleno.
    (r",?\s*with a proven track record (?:in|of)\s+", ", "),
    (r",?\s*with a proven ability to\s+", ", "),
    (r"\bProven ability to\s+", "\x00"),
    (r"\bProven track record (?:in|of)\s+", "\x00"),
    (r",?\s*with a strong background (?:in|working with)\s+", ", experienced in "),
    (r",?\s*and is passionate about\s+", ", focused on "),
    (r"\bPassionate about\s+", "\x00focused on "),
    (r"\bresults-driven\s+", "\x00"),
    (r"\bdynamic professional\b", "professional"),
    (r"\bdetail-oriented\s+", "\x00"),
    (r"\bteam player\b", "collaborative contributor"),
]

# Reemplazo exacto: no cambia nada más de la oración.
_PLAIN_VERBS = {"utilize": "use", "utilizes": "uses", "utilized": "used", "utilizing": "using"}
_UTILIZE = re.compile(r"\butiliz(?:es|ed|ing|e)\b", re.IGNORECASE)

_PUFFERY = [re.compile(p, re.IGNORECASE) for p in (
    r"\b" + _INTENSIFIER + r"\s+(?!(?:and|or|in|on|at|by|of|for|to|with|from|as|than)\b)[a-z][\w-]*",
    r"\b(?:efficient|proficient|skilled|adept|expert|excels?|talented|well-versed)\s+(?:in|at|with)\b",
    r"\b(?:strong|proven|exceptional|excellent|outstanding|demonstrated)\s+(?:ability|track record|"
    r"skills?|background|expertise|communication|understanding|command)\b",
    r"\b(?:results-driven|detail-oriented|passionate|seasoned|accomplished professional|team player)\b",
    r"\b(?:seamless(?:ly)?|meticulous(?:ly)?|cutting-edge|world-class|best-in-class|top-notch|robust)\b",
    r"\bdynamic\s+(?:professional|environments?|individual|leader)\b",
    # "leveraged buyout / finance / loans" es vocabulario financiero, no relleno.
    r"\b(?:leveraging|leverages|leveraged(?!\s+(?:buy-?outs?|financ\w+|loans?|lending|leas\w+|debt|"
    r"credit|recap\w*|etfs?|products?|portfolios?|positions?)\b))\b",
    r"\b(?:utiliz(?:e|es|ed|ing)|spearhead(?:s|ed|ing)?)\b",
    # Cola de propósito. Con un número adentro es un resultado, no relleno.
    r"(?:,\s*(?:thereby\s+|while\s+|and\s+)?|\s+(?:while|thereby|and)\s+)(?:ensuring|enhancing|driving|fostering|"
    r"optimizing|maximizing|facilitating|contributing to)\b[^.;\d]*(?=[.;]|$)",
    r"\bto ensure\b[^.;,\d]*(?=[.;,]|$)",
)]

MAX_STYLE_ISSUES = 25


def _flat(text: Any) -> str:
    plain = html.unescape(re.sub(r"<[^>]+>", " ", str(text or "")))
    return re.sub(r"\s+", " ", plain).strip().lstrip("-•–* ").strip().lower()


def find_puffery(text: Any, keep: str = "") -> List[str]:
    """Frases infladas del texto. `keep` = lo que escribió la recruiter, que no se marca."""
    raw = str(text or "")
    keep_flat = _flat(keep)
    found: List[str] = []
    for rx in _PUFFERY:
        for m in rx.finditer(raw):
            phrase = m.group(0).strip(" ,")
            if phrase and phrase not in found and not (keep_flat and phrase.lower() in keep_flat):
                found.append(phrase)
    return found


def style_issues(draft: Dict[str, Any], keep: str = "") -> List[str]:
    """Un aviso por oración o bullet inflado, listo para `repair_messages()`."""
    from utils.resume_coverage import _draft_sentences
    issues = []
    for where, sentence in _draft_sentences(draft):
        hits = find_puffery(sentence, keep)
        if hits:
            quoted = ", ".join('"%s"' % h for h in hits)
            issues.append(
                f"INFLATED WORDING in {where}: \"{sentence}\" uses {quoted}. Rewrite it plainly: "
                f"keep every tool, number, client and deliverable, cut the rest. Drop a closing "
                f"purpose clause unless it states a concrete result. Do not drop any other detail."
            )
    return issues[:MAX_STYLE_ISSUES]


def _article(word: str) -> str:
    w = word.lower()
    if re.match(r"(?:uni(?!n)|use|usa|eu|one\b|once\b)", w):
        return "a"
    return "an" if w[0] in "aeiou" or re.match(r"(?:hour|honest|honor)", w) else "a"


def scrub_puffery(text: Any, keep: str = "") -> str:
    """Borra intensificadores y muletillas de CV. Si no hay nada que sacar, devuelve lo mismo."""
    original = str(text or "")
    keep_flat = _flat(keep)

    def drop(m):
        nxt = m.group("next")
        if keep_flat and f"{m.group('word')} {nxt}".lower() in keep_flat:
            return m.group(0)
        # Mayúscula en el medio de una oración = nombre propio ("Truly Media").
        if m.group("word")[0].isupper() and nxt[0].isupper():
            return m.group(0)
        art = m.group("article")
        if not art:
            return "\x00" + nxt
        fixed = _article(nxt)
        return (fixed.capitalize() if art[0].isupper() else fixed) + " " + nxt

    out = _SCRUB_INTENSIFIER.sub(drop, original)
    for pattern, replacement in _FILLER_PATTERNS:
        out = re.sub(pattern, lambda m, r=replacement: (
            m.group(0) if keep_flat and _flat(m.group(0)).strip(" ,") in keep_flat else r
        ), out, flags=re.IGNORECASE)

    def plain_verb(m):
        word = m.group(0)
        if keep_flat and word.lower() in keep_flat:
            return word
        plain = _PLAIN_VERBS[word.lower()]
        return plain.capitalize() if word[0].isupper() else plain

    out = _UTILIZE.sub(plain_verb, out)
    if out == original:
        return original
    # \x00 marca dónde se borró: sólo ahí se corrige la mayúscula de inicio de oración.
    out = re.sub(r"((?:^|[.!?]\s+|>\s*)(?:[-•–*]\s*)?)\x00+\s*([a-z])",
                 lambda m: m.group(1) + m.group(2).upper(), out, flags=re.MULTILINE)
    out = out.replace("\x00", "")
    out = re.sub(r"[ \t]{2,}", " ", out)
    out = re.sub(r"[ \t]+([,.;])", r"\1", out)
    return re.sub(r",\s*,", ",", out)


def scrub_new_text(new: Any, old: Any, keep: str = "") -> str:
    """`scrub_puffery()` sólo sobre las oraciones que no estaban en la versión anterior.

    Es para los editores ✨: lo que la recruiter no pidió cambiar vuelve idéntico.
    """
    old_flat = _flat(old)
    parts = re.split(r"(</?(?:ul|ol|li|p|br|div)\b[^>]*>|\n|(?<=[.!?])\s+)", str(new or ""), flags=re.I)
    return "".join(
        part if not _flat(part) or _flat(part) in old_flat else scrub_puffery(part, keep)
        for part in parts
    )


def lost_numbers(before: Dict[str, Any], after: Dict[str, Any]) -> List[str]:
    """Cifras del borrador que la reparación perdió. Los "N years" no cuentan: corregir el
    umbral copiado del cliente es justamente una de las cosas que hace la reparación."""
    from utils.resume_coverage import _YEARS_RE, _draft_sentences

    def numbers(draft):
        text = " ".join(s for _w, s in _draft_sentences(draft))
        return set(re.findall(r"\d+(?:[.,]\d+)*", _YEARS_RE.sub(" ", text)))

    return sorted(numbers(before) - numbers(after))

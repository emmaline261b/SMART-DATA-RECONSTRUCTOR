"""Deterministic filler text (original sentences, no external sources)."""

import random

GENERIC = [
    "The reconstruction pipeline reads every page and records the position of each text run.",
    "Structure is inferred from typography, spacing and the vector graphics drawn on the page.",
    "A heading usually starts a new section and is followed by one or more paragraphs.",
    "Readers should not rely on the visual order of fragments in the content stream.",
    "Tables are detected from ruling lines first and from aligned text columns second.",
    "Every logical element keeps references to the physical fragments it was built from.",
    "This paragraph exists to make the page longer and to create realistic line wrapping.",
    "The same document can be exported many times without changing its logical structure.",
    "Short sentences and long sentences are mixed so that paragraphs have varied lengths.",
    "Page headers and footers repeat on every page and must not be confused with body text.",
    "Numbers such as 12.5, 2027 and 3.4% appear in the text to test tokenisation.",
    "Lists may be nested and their markers can be bullets, numbers or letters.",
    "When a paragraph continues on the next page it should still be one logical block.",
    "Captions describe tables or figures and are normally set in a smaller font.",
]

FEES = [
    "We may change our fees and charges, and we will tell you at least two months in advance.",
    "Fees are taken from your account on the date shown in your monthly statement.",
    "If you do not have enough money in your account, we may refuse a payment.",
    "Arranged overdraft interest is calculated daily and charged monthly in arrears.",
    "There is no charge for using our cash machines in the United Kingdom.",
    "Payments made in a foreign currency are converted using the network exchange rate.",
    "You can avoid most charges by managing your account through online banking.",
    "Charges for services not listed here will be agreed with you before we provide them.",
    "The representative APR applies to arranged overdrafts of up to five thousand pounds.",
    "A non-sterling transaction fee applies to card payments made abroad.",
]

MEDICAL = [
    "The patient was admitted via the emergency department with a two day history of symptoms.",
    "Observations on arrival were stable and the patient remained alert throughout.",
    "Blood tests showed a mildly raised inflammatory marker which improved with treatment.",
    "The patient was reviewed daily by the ward team and mobilised independently.",
    "Discharge was agreed after a multidisciplinary review on the morning of the fifth day.",
    "The general practitioner is asked to review the medication in two weeks.",
    "No adverse reactions to medication were recorded during this admission.",
    "The patient and family were given written information and understood the plan.",
]


def paragraph(rng: random.Random, bank: list[str], sentences: tuple[int, int] = (2, 5)) -> str:
    count = rng.randint(*sentences)
    return " ".join(rng.choice(bank) for _ in range(count))

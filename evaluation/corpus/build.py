"""Build the test corpus: DOCX -> (tagged) PDF + ground-truth outline.

Usage::

    python -m evaluation.corpus.build                 # all scenarios
    python -m evaluation.corpus.build S04 S08         # selected scenarios
    python -m evaluation.corpus.build --extra my_docs # also convert your own DOCX files
    python -m evaluation.corpus.build --external pairs --no-scenarios
                                                      # add ready PDF+DOCX pairs only

Outputs go to ``evaluation/corpus/docs``:
``<id>.docx``, ``<id>.pdf``, ``<id>.gt.json``, ``<id>.gt.md`` and the
robustness variants ``<id>@<variant>.pdf`` (see ``variants.py``).
``--external`` takes a folder of pairs ``<name>.pdf`` + ``<name>.docx``
where the PDF was produced elsewhere (Word, Google Docs ...). The PDF is
used as is and the ground truth comes from the DOCX; files are added as
``X_<name>.*``.

Rebuilding a scenario changes its PDF, which invalidates stored layout
placements for it (they are tied to the PDF by its SHA-256). Use
``--no-scenarios`` to add files without touching the existing corpus.

Requires LibreOffice (``soffice``) on PATH for scenarios and ``--extra``.
"""

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from evaluation.ground_truth import outline_from_docx

from .scenarios import SCENARIOS
from .variants import VARIANTS, make_variants

DOCS_DIR = Path(__file__).resolve().parent / "docs"

# Tagged PDF, like most PDFs exported from Word. The engines ignore tags,
# so this does not help or hurt them.
PDF_FILTER = 'pdf:writer_pdf_Export:{"UseTaggedPDF":{"type":"boolean","value":"true"}}'


def soffice_binary() -> str:
    for name in ("soffice", "libreoffice"):
        found = shutil.which(name)
        if found:
            return found
    mac = Path("/Applications/LibreOffice.app/Contents/MacOS/soffice")
    if mac.exists():
        return str(mac)
    sys.exit("LibreOffice (soffice) not found on PATH.")


def to_pdf(docx_files: list[Path], out_dir: Path) -> None:
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run(
            [
                soffice_binary(),
                f"-env:UserInstallation=file://{profile}",
                "--headless",
                "--convert-to",
                PDF_FILTER,
                "--outdir",
                str(out_dir),
                *map(str, docx_files),
            ],
            check=True,
            capture_output=True,
            timeout=600,
        )


def write_ground_truth(docx: Path) -> None:
    outline = outline_from_docx(docx)
    outline.save(docx.with_suffix(".gt.json"))
    docx.with_suffix(".gt.md").write_text(outline.to_markdown(), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("scenarios", nargs="*", help="scenario ids or prefixes (default: all)")
    parser.add_argument("--extra", type=Path, help="folder with your own .docx files to add to the corpus")
    parser.add_argument("--external", type=Path, help="folder with <name>.pdf + <name>.docx pairs (PDF used as is)")
    parser.add_argument("--no-scenarios", action="store_true", help="do not (re)build the generated scenarios")
    parser.add_argument(
        "--variants", nargs="*", default=list(VARIANTS),
        help=f"robustness variants to create (default: all of {', '.join(VARIANTS)}; pass none to skip)",
    )
    args = parser.parse_args()

    DOCS_DIR.mkdir(parents=True, exist_ok=True)

    selected = [] if args.no_scenarios else [
        name for name in SCENARIOS
        if not args.scenarios or any(name.startswith(prefix) for prefix in args.scenarios)
    ]

    docx_files: list[Path] = []
    for name in selected:
        path = DOCS_DIR / f"{name}.docx"
        SCENARIOS[name]().save(str(path))
        docx_files.append(path)

    if args.extra:
        for source in sorted(args.extra.glob("*.docx")):
            target = DOCS_DIR / f"X_{source.stem}.docx"
            shutil.copy(source, target)
            docx_files.append(target)

    if docx_files:
        to_pdf(docx_files, DOCS_DIR)

    if args.external:
        for pdf in sorted(args.external.glob("*.pdf")):
            docx = pdf.with_suffix(".docx")
            if not docx.exists():
                print(f"skipped {pdf.name}: no {docx.name}")
                continue
            target = DOCS_DIR / f"X_{pdf.stem}.docx"
            shutil.copy(docx, target)
            shutil.copy(pdf, target.with_suffix(".pdf"))
            docx_files.append(target)

    for docx in docx_files:
        write_ground_truth(docx)
        made = make_variants(docx.with_suffix(".pdf"), args.variants) if args.variants else []
        print(f"built {docx.stem} (+{len(made)} variants)")


if __name__ == "__main__":
    main()

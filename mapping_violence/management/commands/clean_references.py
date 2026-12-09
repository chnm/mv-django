"""
Replace raw source IDs in Crime.reference with clean citations from a lookup TSV.

Usage:
    uv run manage.py clean_references sources.tsv            # dry-run report
    uv run manage.py clean_references sources.tsv --apply    # write changes

The TSV needs `source_id` and `Note` columns. A reference such as
"ASVe.Gen.197A_106|ASVe.IS.1256A_12" becomes the Notes for ASVe.Gen.197A and
ASVe.IS.1256A joined with "; ". The trailing "_<id>" is dropped and repeated
citations are listed once.

A crime is left unchanged, and reported, when any piece of its reference
matches no known source_id or the result would exceed the field's length.
References that contain no known source_id are not touched.
"""

import csv

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from mapping_violence.models import Crime

MAX_LENGTH = Crime._meta.get_field("reference").max_length


def load_sources(path):
    with open(path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f, delimiter="\t"))
    if not rows or not {"source_id", "Note"} <= set(rows[0]):
        raise CommandError("TSV must have 'source_id' and 'Note' columns.")
    sources = {}
    for row in rows:
        source_id = (row["source_id"] or "").strip()
        note = (row["Note"] or "").strip()
        if not source_id:
            continue
        if not note:
            raise CommandError(f"Source {source_id} has no Note.")
        sources[source_id] = note
    return sources


def match_source(piece, sources):
    """Return the source_id a reference piece names, or None."""
    # Longest first so a source_id that prefixes another can't steal its match.
    for source_id in sorted(sources, key=len, reverse=True):
        if piece == source_id or piece.startswith(source_id + "_"):
            return source_id
    return None


def clean_reference(reference, sources):
    """Return (new_reference, unmatched_pieces); new_reference is None if no ID."""
    pieces = [p.strip() for p in reference.split("|") if p.strip()]
    notes, unmatched = [], []
    for piece in pieces:
        source_id = match_source(piece, sources)
        if source_id is None:
            unmatched.append(piece)
        elif sources[source_id] not in notes:
            notes.append(sources[source_id])
    if not notes:
        return None, unmatched
    return "; ".join(notes), unmatched


class Command(BaseCommand):
    help = "Replace raw source IDs in Crime.reference with clean citations."

    def add_arguments(self, parser):
        parser.add_argument("tsv", help="Lookup TSV with source_id and Note columns")
        parser.add_argument(
            "--apply", action="store_true", help="Write changes (default: dry-run)"
        )

    def handle(self, *args, tsv, apply, **options):
        sources = load_sources(tsv)
        candidates = Q()
        for source_id in sources:
            candidates |= Q(reference__contains=source_id)
        crimes = Crime.objects.filter(candidates).only("id", "number", "reference")

        to_update, unmatched, too_long = [], [], []
        for crime in crimes:
            new, unknown = clean_reference(crime.reference, sources)
            if new is None or new == crime.reference:
                continue
            if unknown:
                unmatched.append((crime, unknown))
            elif len(new) > MAX_LENGTH:
                too_long.append((crime, len(new)))
            else:
                crime.old_reference = crime.reference
                crime.reference = new
                to_update.append(crime)

        for crime in to_update[:5]:
            self.stdout.write(f"  {crime.number or crime.pk}: {crime.old_reference}")
            self.stdout.write(f"    -> {crime.reference}")
        for crime, unknown in unmatched:
            self.stdout.write(
                self.style.WARNING(
                    f"  SKIP {crime.number or crime.pk}: unknown source(s) "
                    + ", ".join(unknown)
                )
            )
        for crime, length in too_long:
            self.stdout.write(
                self.style.WARNING(
                    f"  SKIP {crime.number or crime.pk}: {length} chars "
                    f"exceeds {MAX_LENGTH}"
                )
            )
        self.stdout.write(
            f"{len(to_update)} to update, {len(unmatched)} with unknown sources, "
            f"{len(too_long)} too long."
        )

        if not apply:
            self.stdout.write("Dry run; nothing changed. Re-run with --apply.")
            return
        with transaction.atomic():
            Crime.objects.bulk_update(to_update, ["reference"], batch_size=500)
        self.stdout.write(self.style.SUCCESS(f"Updated {len(to_update)} crimes."))

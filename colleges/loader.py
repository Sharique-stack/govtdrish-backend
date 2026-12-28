"""Validate the college CSV files and load them without overwriting any filled value."""
import csv
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.parse import urlparse

from django.db import transaction

from .choices import (
    COUNSELLINGS, FACT_KINDS, FEE_PERIODS, GENDER_POOLS, INSTITUTION_TYPES, NAAC_GRADES, NIRF_LISTS,
    OWNERSHIP_TYPES, PHOTO_LICENCES, QUOTAS, SEAT_TYPES,
)
from .models import (
    College, CollegeFact, CollegePhoto, CollegeSource, Course, Cutoff, Exam, Placement, Ranking, Stream,
    photo_problems,
)

COLUMNS = {
    "colleges.csv": (
        "slug", "name", "city", "district", "state", "ownership_type", "institution_type",
        "estd_year", "website", "streams", "description",
    ),
    "sources.csv": ("slug", "url", "title", "covers", "checked"),
    "rankings.csv": ("slug", "framework", "list", "year", "rank", "source_url"),
    "courses.csv": (
        "slug", "course_name", "duration_years", "seats", "seats_academic_year",
        "eligibility", "exams", "fee_amount", "fee_period", "fee_academic_year",
        "fee_source_url", "source_url", "checked",
    ),
    "cutoffs.csv": (
        "slug", "course_name", "counselling", "exam", "year", "round", "quota",
        "seat_type", "gender_pool", "opening_rank", "closing_rank", "preparatory",
        "source_url",
    ),
    "photos.csv": (
        "slug", "image_url", "page_url", "caption", "credit", "licence", "licence_url", "position", "checked",
    ),
    "placements.csv": (
        "slug", "list", "programme", "academic_year", "graduated", "placed", "higher_studies",
        "median_salary", "source_url", "checked",
    ),
    "facts.csv": ("slug", "kind", "value", "academic_year", "source_url", "checked"),
}
COVERABLE_FIELDS = ("name", "city", "district", "state", "ownership_type", "institution_type", "estd_year", "website", "streams")
AGGREGATOR_DOMAINS = ("collegedekho.com", "shiksha.com", "careers360.com", "collegedunia.com", "getmyuni.com")
BANNED_DESCRIPTION_WORDS = ("premier", "renowned", "top")

SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
ACADEMIC_YEAR_RE = re.compile(r"^(\d{4})-(\d{2})$")
BANNED_WORD_RE = re.compile(r"\b(?:%s)\b" % "|".join(BANNED_DESCRIPTION_WORDS), re.IGNORECASE)
BATCH = 1000


@dataclass(frozen=True)
class Conflict:
    record: str
    field: str
    db_value: str
    file_value: str


@dataclass(frozen=True)
class RowError:
    file: str
    line: int
    message: str


@dataclass
class LoadReport:
    created: Counter = field(default_factory=Counter)
    filled: Counter = field(default_factory=Counter)
    conflicts: list = field(default_factory=list)
    errors: list = field(default_factory=list)

    def summary(self):
        def counts(counter):
            return ", ".join(f"{kind} {n}" for kind, n in sorted(counter.items())) or "none"
        return (f"Created: {counts(self.created)}\nFilled fields: {counts(self.filled)}\n"
                f"Conflicts: {len(self.conflicts)}\nErrors: {len(self.errors)}")


# --- reading ---------------------------------------------------------------

def _read_rows(path, filename, errors, required=False):
    """Return [(line, {column: stripped value})]; header problems become errors."""
    if not path.exists():
        if required:
            errors.append(RowError(filename, 0, f"{filename} is required but was not found"))
        return []
    with open(path, encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        header = [name.strip() for name in header] if header else []
        if sorted(header) != sorted(COLUMNS[filename]):
            errors.append(RowError(filename, 1, f"header must contain exactly these columns: {', '.join(COLUMNS[filename])}"))
            return []
        rows = []
        for values in reader:
            if not any(value.strip() for value in values):
                continue
            if len(values) != len(header):
                errors.append(RowError(filename, reader.line_num, f"expected {len(header)} columns, found {len(values)}"))
                continue
            rows.append((reader.line_num, {name: value.strip() for name, value in zip(header, values)}))
        return rows


def _split(value):
    items = []
    for item in value.split("|"):
        item = item.strip()
        if item and item not in items:
            items.append(item)
    return items


# --- field checks ----------------------------------------------------------

class RowChecker:
    """Collects the errors of one row; the typed getters return None on failure or when empty."""

    def __init__(self, filename, line, row, errors):
        self.filename, self.line, self.row, self.errors = filename, line, row, errors
        self.ok = True

    def fail(self, message):
        self.ok = False
        self.errors.append(RowError(self.filename, self.line, message))

    def text(self, name, *, max_length, required=False):
        value = self.row[name]
        if required and not value:
            self.fail(f"{name} is required")
        elif len(value) > max_length:
            self.fail(f"{name} is longer than {max_length} characters")
        return value

    def choice(self, name, allowed, *, required=False):
        value = self.row[name]
        if not value:
            if required:
                self.fail(f"{name} is required")
            return ""
        if value not in allowed:
            self.fail(f"{name} must be one of: {', '.join(allowed)} (got {value!r})")
            return ""
        return value

    def integer(self, name, low, high=None, *, required=False):
        value = self.row[name]
        if not value:
            if required:
                self.fail(f"{name} is required")
            return None
        if not re.fullmatch(r"\d+", value) or int(value) < low or (high is not None and int(value) > high):
            bound = f"{low} or more" if high is None else f"from {low} to {high}"
            self.fail(f"{name} must be a whole number {bound} (got {value!r})")
            return None
        return int(value)

    def decimal(self, name):
        value = self.row[name]
        if not value:
            return None
        try:
            number = Decimal(value)
        except InvalidOperation:
            number = None
        if number is None or not number.is_finite() or number <= 0 or number >= 100 or number != number.quantize(Decimal("0.1")):
            self.fail(f"{name} must be a positive number below 100 with at most one decimal (got {value!r})")
            return None
        return number

    def day(self, name, *, required=False):
        value = self.row[name]
        if not value:
            if required:
                self.fail(f"{name} is required")
            return None
        try:
            parsed = date.fromisoformat(value)
        except ValueError:
            self.fail(f"{name} must be an ISO date YYYY-MM-DD (got {value!r})")
            return None
        if parsed > date.today():
            self.fail(f"{name} must not be in the future (got {value})")
            return None
        return parsed

    def academic_year(self, name):
        value = self.row[name]
        if not value:
            return ""
        match = ACADEMIC_YEAR_RE.match(value)
        if not match or (int(match.group(1)) + 1) % 100 != int(match.group(2)):
            self.fail(f"{name} must look like 2026-27 (got {value!r})")
            return ""
        return value

    def url(self, name, *, required=False, max_length=500):
        value = self.row[name]
        if not value:
            if required:
                self.fail(f"{name} is required")
            return ""
        parsed = urlparse(value)
        host = (parsed.hostname or "").lower()
        if parsed.scheme not in ("http", "https") or not host:
            self.fail(f"{name} must be an http(s) URL (got {value!r})")
        elif any(host == domain or host.endswith("." + domain) for domain in AGGREGATOR_DOMAINS):
            self.fail(f"{name} points to an aggregator site, which is not an allowed source ({host})")
        elif len(value) > max_length:
            self.fail(f"{name} is longer than {max_length} characters")
        return value

    def slug(self):
        value = self.row["slug"]
        if not value or not SLUG_RE.match(value) or len(value) > 120:
            self.fail(f"slug must be lowercase words joined by hyphens, at most 120 characters (got {value!r})")
        return value


class Keys:
    """Detects the same key twice within one file."""

    def __init__(self, filename, errors):
        self.filename, self.errors, self.seen = filename, errors, {}

    def check(self, key, line):
        if key in self.seen:
            self.errors.append(RowError(self.filename, line, f"duplicate of line {self.seen[key]}: {key}"))
            return False
        self.seen[key] = line
        return True


# --- validation ------------------------------------------------------------

@dataclass
class Context:
    this_year: int
    db_slugs: set
    db_courses: set
    db_covers: dict
    file_slugs: set
    file_courses: set
    file_covers: dict
    stream_names: set
    exam_names: set


def _validate_colleges(rows, ctx, errors):
    filename, keys, records = "colleges.csv", Keys("colleges.csv", errors), []
    for line, row in rows:
        c = RowChecker(filename, line, row, errors)
        slug = c.slug()
        new = slug not in ctx.db_slugs
        # A new college needs a city, unless the file gives its district instead. An owner is
        # filled in only where a source states it, so it is never required.
        full = new and not row.get("district", "").strip()
        values = {
            "name": c.text("name", max_length=200, required=True),
            "city": c.text("city", max_length=100, required=full),
            "district": c.text("district", max_length=100),
            "state": c.text("state", max_length=100, required=new),
            "ownership_type": c.choice("ownership_type", OWNERSHIP_TYPES),
            "institution_type": c.choice("institution_type", INSTITUTION_TYPES),
            "estd_year": c.integer("estd_year", 1800, ctx.this_year),
            "website": c.url("website", max_length=300),
            "description": row["description"],
        }
        if BANNED_WORD_RE.search(values["description"]):
            c.fail(f"description contains a banned word ({', '.join(BANNED_DESCRIPTION_WORDS)})")
        streams = _split(row["streams"])
        for stream in streams:
            if stream not in ctx.stream_names:
                c.fail(f"streams: unknown stream {stream!r}")
        covered = ctx.file_covers.get(slug, set()) | ctx.db_covers.get(slug, set())
        for name in COVERABLE_FIELDS:
            present = bool(streams) if name == "streams" else values[name] not in (None, "")
            if present and name not in covered:
                c.fail(f"{name} has a value but no source lists it in covers")
        if keys.check(slug, line) and c.ok:
            records.append({"slug": slug, "values": values, "streams": streams})
    return records


def _validate_sources(rows, ctx, errors):
    filename, keys, records = "sources.csv", Keys("sources.csv", errors), []
    for line, row in rows:
        c = RowChecker(filename, line, row, errors)
        slug = c.slug()
        if slug not in ctx.file_slugs | ctx.db_slugs:
            c.fail(f"slug {slug!r} is not in colleges.csv or the database")
        url = c.url("url", required=True)
        title = c.text("title", max_length=200)
        checked = c.day("checked", required=True)
        covers = _split(row["covers"])
        if keys.check((slug, url), line) and c.ok:
            records.append({"slug": slug, "url": url, "title": title, "covers": covers, "checked": checked})
    return records


def _validate_rankings(rows, ctx, errors):
    filename, keys, records = "rankings.csv", Keys("rankings.csv", errors), []
    for line, row in rows:
        c = RowChecker(filename, line, row, errors)
        slug = c.slug()
        if slug not in ctx.file_slugs | ctx.db_slugs:
            c.fail(f"slug {slug!r} is not in colleges.csv or the database")
        framework = c.choice("framework", ("NIRF",), required=True)
        list_name = c.choice("list", NIRF_LISTS, required=True)
        year = c.integer("year", 2016, ctx.this_year, required=True)
        rank = c.integer("rank", 1, 100, required=True)
        source_url = c.url("source_url", required=True)
        if keys.check((slug, framework, list_name, year), line) and c.ok:
            records.append({"slug": slug, "framework": framework, "list_name": list_name, "year": year,
                            "values": {"rank": rank, "source_url": source_url}})
    return records


def _validate_courses(rows, ctx, errors):
    filename, keys, records = "courses.csv", Keys("courses.csv", errors), []
    for line, row in rows:
        c = RowChecker(filename, line, row, errors)
        slug = c.slug()
        if slug not in ctx.file_slugs | ctx.db_slugs:
            c.fail(f"slug {slug!r} is not in colleges.csv or the database")
        name = c.text("course_name", max_length=200, required=True)
        values = {
            "duration_years": c.decimal("duration_years"),
            "seats": c.integer("seats", 1),
            "seats_academic_year": c.academic_year("seats_academic_year"),
            "eligibility": c.text("eligibility", max_length=255),
            "fee_amount": c.integer("fee_amount", 1),
            "fee_period": c.choice("fee_period", FEE_PERIODS, required=bool(row["fee_amount"])),
            "fee_academic_year": c.academic_year("fee_academic_year"),
            "fee_source_url": c.url("fee_source_url"),
            "source_url": c.url("source_url", required=True),
            "checked": c.day("checked"),
        }
        if row["fee_amount"]:
            if not row["fee_academic_year"]:
                c.fail("fee_academic_year is required when fee_amount is set")
            if not row["fee_source_url"]:
                c.fail("fee_source_url is required when fee_amount is set")
            values["fee_checked"] = values["checked"]
        else:
            values["fee_checked"] = None
        exams = _split(row["exams"])
        for exam in exams:
            if exam not in ctx.exam_names:
                c.fail(f"exams: unknown exam {exam!r}")
        if keys.check((slug, name), line) and c.ok:
            records.append({"slug": slug, "name": name, "values": values, "exams": exams})
    return records


def _validate_cutoffs(rows, ctx, errors):
    filename, keys, records = "cutoffs.csv", Keys("cutoffs.csv", errors), []
    for line, row in rows:
        c = RowChecker(filename, line, row, errors)
        slug = c.slug()
        if slug not in ctx.file_slugs | ctx.db_slugs:
            c.fail(f"slug {slug!r} is not in colleges.csv or the database")
        course_name = c.text("course_name", max_length=200, required=True)
        if course_name and (slug, course_name) not in ctx.file_courses | ctx.db_courses:
            c.fail(f"course {course_name!r} is not in courses.csv or the database for {slug!r}")
        counselling = c.choice("counselling", COUNSELLINGS, required=True)
        exam = row["exam"]
        if exam not in ctx.exam_names:
            c.fail(f"exam: unknown exam {exam!r}")
        year = c.integer("year", 2015, ctx.this_year, required=True)
        round_ = c.integer("round", 1, required=True)
        quota = c.choice("quota", QUOTAS, required=True)
        seat_type = c.choice("seat_type", SEAT_TYPES, required=True)
        gender_pool = c.choice("gender_pool", GENDER_POOLS, required=True)
        opening = c.integer("opening_rank", 1, required=True)
        closing = c.integer("closing_rank", 1, required=True)
        if opening is not None and closing is not None and opening > closing:
            c.fail(f"opening_rank ({opening}) must not be greater than closing_rank ({closing})")
        preparatory = c.choice("preparatory", ("Y", "N")) == "Y"
        source_url = c.url("source_url", required=True)
        key = (slug, course_name, counselling, year, round_, quota, seat_type, gender_pool)
        if keys.check(key, line) and c.ok:
            records.append({
                "slug": slug, "course_name": course_name, "counselling": counselling, "year": year,
                "round": round_, "quota": quota, "seat_type": seat_type, "gender_pool": gender_pool,
                "exam": exam,
                "values": {"opening_rank": opening, "closing_rank": closing, "preparatory": preparatory,
                           "source_url": source_url},
            })
    return records


def _known_slug(c, ctx):
    slug = c.slug()
    if slug not in ctx.file_slugs | ctx.db_slugs:
        c.fail(f"slug {slug!r} is not in colleges.csv or the database")
    return slug


def _validate_photos(rows, ctx, errors):
    filename, keys, records = "photos.csv", Keys("photos.csv", errors), []
    for line, row in rows:
        c = RowChecker(filename, line, row, errors)
        slug = _known_slug(c, ctx)
        image_url = c.url("image_url", required=True)
        values = {
            "page_url": c.url("page_url"),
            "caption": c.text("caption", max_length=200),
            "credit": c.text("credit", max_length=200, required=True),
            "licence": c.choice("licence", PHOTO_LICENCES, required=True),
            "licence_url": c.url("licence_url", max_length=300),
            "position": c.integer("position", 0, 1000) or 0,
            "checked": c.day("checked", required=True),
        }
        for problem in photo_problems(image_url, values["page_url"], values["licence"], values["licence_url"]):
            c.fail(problem)
        if keys.check((slug, image_url), line) and c.ok:
            records.append({"slug": slug, "key": {"image_url": image_url}, "values": values})
    return records


def _validate_placements(rows, ctx, errors):
    filename, keys, records = "placements.csv", Keys("placements.csv", errors), []
    for line, row in rows:
        c = RowChecker(filename, line, row, errors)
        slug = _known_slug(c, ctx)
        key = {
            "list_name": c.choice("list", NIRF_LISTS),
            "programme": c.text("programme", max_length=100, required=True),
            "academic_year": c.academic_year("academic_year"),
        }
        if not row["academic_year"]:
            c.fail("academic_year is required")
        values = {
            "graduated": c.integer("graduated", 0),
            "placed": c.integer("placed", 0),
            "higher_studies": c.integer("higher_studies", 0),
            "median_salary": c.integer("median_salary", 1),
            "source_url": c.url("source_url", required=True),
            "checked": c.day("checked", required=True),
        }
        if all(values[name] is None for name in ("graduated", "placed", "higher_studies", "median_salary")):
            c.fail("a placement row needs at least one number")
        if keys.check((slug, *key.values()), line) and c.ok:
            records.append({"slug": slug, "key": key, "values": values})
    return records


def _validate_facts(rows, ctx, errors):
    filename, keys, records = "facts.csv", Keys("facts.csv", errors), []
    for line, row in rows:
        c = RowChecker(filename, line, row, errors)
        slug = _known_slug(c, ctx)
        kind = c.choice("kind", FACT_KINDS, required=True)
        values = {
            "value": c.text("value", max_length=300, required=True),
            "academic_year": c.academic_year("academic_year"),
            "source_url": c.url("source_url", required=True),
            "checked": c.day("checked", required=True),
        }
        if kind == "NAAC grade" and values["value"] not in NAAC_GRADES:
            c.fail(f"a NAAC grade must be one of: {', '.join(NAAC_GRADES)} (got {values['value']!r})")
        if kind == "Email" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", values["value"]):
            c.fail(f"not an email address: {values['value']!r}")
        if kind == "Hostel fee" and not values["academic_year"]:
            c.fail("academic_year is required for a hostel fee")
        if keys.check((slug, kind), line) and c.ok:
            records.append({"slug": slug, "key": {"kind": kind}, "values": values})
    return records


def _validate(data_dir, report):
    errors = report.errors
    raw = {name: _read_rows(data_dir / name, name, errors, required=(name == "colleges.csv")) for name in COLUMNS}
    file_covers = {}
    for _, row in raw["sources.csv"]:
        file_covers.setdefault(row["slug"], set()).update(_split(row["covers"]))
    db_covers = {}
    for source in CollegeSource.objects.select_related("college"):
        db_covers.setdefault(source.college.slug, set()).update(source.covers)
    ctx = Context(
        this_year=date.today().year,
        db_slugs=set(College.objects.values_list("slug", flat=True)),
        db_courses=set(Course.objects.values_list("college__slug", "name")),
        db_covers=db_covers,
        file_slugs={row["slug"] for _, row in raw["colleges.csv"]},
        file_courses={(row["slug"], row["course_name"]) for _, row in raw["courses.csv"]},
        file_covers=file_covers,
        stream_names=set(Stream.objects.values_list("name", flat=True)),
        exam_names=set(Exam.objects.values_list("short_name", flat=True)),
    )
    return {
        "colleges": _validate_colleges(raw["colleges.csv"], ctx, errors),
        "sources": _validate_sources(raw["sources.csv"], ctx, errors),
        "rankings": _validate_rankings(raw["rankings.csv"], ctx, errors),
        "courses": _validate_courses(raw["courses.csv"], ctx, errors),
        "cutoffs": _validate_cutoffs(raw["cutoffs.csv"], ctx, errors),
        "photos": _validate_photos(raw["photos.csv"], ctx, errors),
        "placements": _validate_placements(raw["placements.csv"], ctx, errors),
        "facts": _validate_facts(raw["facts.csv"], ctx, errors),
    }


# --- writing ---------------------------------------------------------------

FEE_GROUP = frozenset({"fee_amount", "fee_period", "fee_academic_year", "fee_source_url", "fee_checked"})
DETAILS_GROUP = frozenset({"duration_years", "seats", "seats_academic_year", "eligibility", "source_url", "checked"})


def _empty(value):
    return value is None or value == ""


def _conflicting(obj, values):
    """Names of fields where both the database and the file hold different non-empty values."""
    return {name for name, new in values.items()
            if not _empty(new) and not _empty(getattr(obj, name)) and getattr(obj, name) != new}


def _fill(obj, record_key, values, report, kind, groups=(), blocked=()):
    """Fill empty fields of obj from values and report differing non-empty ones.

    A field in a group is filled only if no field of that group conflicts, so a
    value is never given the source of a different value. Returns (changed, conflicted).
    """
    conflicted = _conflicting(obj, values)
    for name in values:
        if name in conflicted:
            report.conflicts.append(Conflict(record_key, name, str(getattr(obj, name)), str(values[name])))
    skip = set(blocked) | conflicted
    for group in groups:
        if conflicted & group:
            skip |= group
    changed = set()
    for name, new in values.items():
        if name not in skip and not _empty(new) and _empty(getattr(obj, name)):
            setattr(obj, name, new)
            changed.add(name)
            report.filled[kind] += 1
    return changed, conflicted


def _save(model, new_objects, dirty, report, kind):
    """bulk_create the new objects and bulk_update the changed ones (obj -> field names)."""
    model.objects.bulk_create(new_objects, batch_size=BATCH)
    report.created[kind] += len(new_objects)
    fields = sorted(set().union(*dirty.values())) if dirty else []
    if fields:
        model.objects.bulk_update(list(dirty), fields, batch_size=BATCH)


def _add_links(through, left, right, wanted, existing):
    """Create missing (left_id, right_id) links. Returns how many were added."""
    missing = [pair for pair in dict.fromkeys(wanted) if pair not in existing]
    through.objects.bulk_create([through(**{left: a, right: b}) for a, b in missing], batch_size=BATCH)
    return len(missing)


def _write_colleges(records, report):
    existing = {c.slug: c for c in College.objects.all()}
    new, dirty, conflicted_fields = [], {}, {}
    for rec in records:
        college = existing.get(rec["slug"])
        if college is None:
            new.append(College(slug=rec["slug"], **rec["values"]))
        else:
            # A description built from the file's facts must not sit next to different database facts.
            clash = _conflicting(college, rec["values"]) & set(COVERABLE_FIELDS)
            blocked = {"description"} if clash else ()
            changed, _ = _fill(college, f"college:{rec['slug']}", rec["values"], report, "college", blocked=blocked)
            conflicted_fields[rec["slug"]] = clash
            if changed:
                dirty[college] = changed
    _save(College, new, dirty, report, "college")
    colleges = {c.slug: c for c in College.objects.all()}

    streams = {s.name: s.id for s in Stream.objects.all()}
    through = College.streams.through
    linked = set(through.objects.values_list("college_id", "stream_id"))
    for rec in records:
        wanted = [(colleges[rec["slug"]].id, streams[name]) for name in rec["streams"]]
        added = _add_links(through, "college_id", "stream_id", wanted, linked)
        if rec["slug"] in existing:
            report.filled["college"] += added
        linked.update(wanted)
    return colleges, conflicted_fields


def _write_sources(records, colleges, conflicted_fields, report):
    existing = {(s.college.slug, s.url): s for s in CollegeSource.objects.select_related("college")}
    new, dirty = [], {}
    for rec in records:
        source = existing.get((rec["slug"], rec["url"]))
        # A source never covers a field whose database value the file contradicts.
        covers = [name for name in rec["covers"] if name not in conflicted_fields.get(rec["slug"], ())]
        if source is None:
            new.append(CollegeSource(college=colleges[rec["slug"]], url=rec["url"], title=rec["title"],
                                     covers=covers, checked=rec["checked"]))
            continue
        key = f"source:{rec['slug']}:{rec['url']}"
        changed, _ = _fill(source, key, {"title": rec["title"], "checked": rec["checked"]}, report, "source")
        extra = [name for name in covers if name not in source.covers]
        if extra:
            source.covers = source.covers + extra
            changed.add("covers")
            report.filled["source"] += 1
        if changed:
            dirty[source] = changed
    _save(CollegeSource, new, dirty, report, "source")


def _write_rankings(records, colleges, report):
    existing = {(r.college.slug, r.framework, r.list_name, r.year): r
                for r in Ranking.objects.select_related("college")}
    new, dirty = [], {}
    for rec in records:
        key = (rec["slug"], rec["framework"], rec["list_name"], rec["year"])
        ranking = existing.get(key)
        if ranking is None:
            new.append(Ranking(college=colleges[rec["slug"]], framework=rec["framework"],
                               list_name=rec["list_name"], year=rec["year"], **rec["values"]))
            continue
        changed, _ = _fill(ranking, "ranking:" + ":".join(map(str, key)), rec["values"], report, "ranking")
        if changed:
            dirty[ranking] = changed
    _save(Ranking, new, dirty, report, "ranking")


def _write_courses(records, colleges, report):
    existing = {(c.college.slug, c.name): c for c in Course.objects.select_related("college")}
    new, dirty, details_conflict = [], {}, set()
    for rec in records:
        course = existing.get((rec["slug"], rec["name"]))
        if course is None:
            new.append(Course(college=colleges[rec["slug"]], name=rec["name"], **rec["values"]))
        else:
            changed, conflicted = _fill(course, f"course:{rec['slug']}:{rec['name']}", rec["values"], report,
                                        "course", groups=(FEE_GROUP, DETAILS_GROUP))
            if conflicted & DETAILS_GROUP:
                details_conflict.add((rec["slug"], rec["name"]))
            if changed:
                dirty[course] = changed
    _save(Course, new, dirty, report, "course")
    courses = {(c.college.slug, c.name): c for c in Course.objects.select_related("college")}

    exams = {e.short_name: e.id for e in Exam.objects.all()}
    through = Course.exams_accepted.through
    linked = set(through.objects.values_list("course_id", "exam_id"))
    for rec in records:
        course = courses[(rec["slug"], rec["name"])]
        if (rec["slug"], rec["name"]) in details_conflict:
            continue
        wanted = [(course.id, exams[name]) for name in rec["exams"]]
        added = _add_links(through, "course_id", "exam_id", wanted, linked)
        if (rec["slug"], rec["name"]) in existing:
            report.filled["course"] += added
        linked.update(wanted)
    return courses


def _write_cutoffs(records, colleges, courses, report):
    def key_of(slug, course_name, rec):
        return (slug, course_name, rec["counselling"], rec["year"], rec["round"],
                rec["quota"], rec["seat_type"], rec["gender_pool"])

    existing = {}
    for cutoff in Cutoff.objects.select_related("college", "course", "exam"):
        existing[(cutoff.college.slug, cutoff.course.name if cutoff.course else "", cutoff.counselling,
                  cutoff.year, cutoff.round, cutoff.quota, cutoff.seat_type, cutoff.gender_pool)] = cutoff
    exams = {e.short_name: e for e in Exam.objects.all()}
    new, dirty = [], {}
    for rec in records:
        key = key_of(rec["slug"], rec["course_name"], rec)
        cutoff = existing.get(key)
        if cutoff is None:
            course = courses[(rec["slug"], rec["course_name"])]
            new.append(Cutoff(college=colleges[rec["slug"]], course=course, counselling=rec["counselling"],
                              year=rec["year"], round=rec["round"], quota=rec["quota"],
                              seat_type=rec["seat_type"], gender_pool=rec["gender_pool"],
                              exam=exams[rec["exam"]], **rec["values"]))
            continue
        record_key = "cutoff:" + ":".join(map(str, key))
        changed, _ = _fill(cutoff, record_key, rec["values"], report, "cutoff")
        if cutoff.exam.short_name != rec["exam"]:
            report.conflicts.append(Conflict(record_key, "exam", cutoff.exam.short_name, rec["exam"]))
        if changed:
            dirty[cutoff] = changed
    _save(Cutoff, new, dirty, report, "cutoff")


def _write_details(model, kind, records, colleges, report):
    """Photos, placements and facts: one row per key, each with its own source. A row whose numbers
    differ from the database is reported and left as it is, so a value never gets another's source."""
    if not records:
        return
    names = list(records[0]["key"])
    existing = {(o.college.slug, *(getattr(o, n) for n in names)): o
                for o in model.objects.select_related("college")}
    new, dirty = [], {}
    for rec in records:
        key = (rec["slug"], *rec["key"].values())
        obj = existing.get(key)
        if obj is None:
            new.append(model(college=colleges[rec["slug"]], **rec["key"], **rec["values"]))
            continue
        changed, _ = _fill(obj, f"{kind}:" + ":".join(map(str, key)), rec["values"], report, kind,
                           groups=(frozenset(rec["values"]),))
        if changed:
            dirty[obj] = changed
    _save(model, new, dirty, report, kind)


def load_college_data(data_dir, *, dry_run=False):
    data_dir = Path(data_dir)
    report = LoadReport()
    records = _validate(data_dir, report)
    if report.errors:
        return report
    with transaction.atomic():
        colleges, conflicted_fields = _write_colleges(records["colleges"], report)
        _write_sources(records["sources"], colleges, conflicted_fields, report)
        _write_rankings(records["rankings"], colleges, report)
        courses = _write_courses(records["courses"], colleges, report)
        _write_cutoffs(records["cutoffs"], colleges, courses, report)
        _write_details(CollegePhoto, "photo", records["photos"], colleges, report)
        _write_details(Placement, "placement", records["placements"], colleges, report)
        _write_details(CollegeFact, "fact", records["facts"], colleges, report)
        if dry_run:
            transaction.set_rollback(True)
    return report

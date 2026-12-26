from django.db import models

from .choices import (
    COUNSELLINGS, FEE_PERIODS, GENDER_POOLS, INSTITUTION_TYPES, NIRF_LISTS,
    OWNERSHIP_TYPES, QUOTAS, SEAT_TYPES, as_choices,
)


class Stream(models.Model):
    name = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(max_length=50, unique=True)

    def __str__(self):
        return self.name


class Exam(models.Model):
    name = models.CharField(max_length=100, unique=True)
    short_name = models.CharField(max_length=30, unique=True)
    slug = models.SlugField(max_length=40, unique=True)

    def __str__(self):
        return self.short_name


class College(models.Model):
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=120, unique=True)
    # A college from a list that names only a district has no city and no stated owner.
    city = models.CharField(max_length=100, blank=True)
    district = models.CharField(max_length=100, blank=True)
    state = models.CharField(max_length=100)
    ownership_type = models.CharField(max_length=30, blank=True, choices=as_choices(OWNERSHIP_TYPES))
    institution_type = models.CharField(max_length=40, blank=True, choices=as_choices(INSTITUTION_TYPES))
    estd_year = models.IntegerField(null=True, blank=True)
    website = models.URLField(max_length=300, blank=True)
    description = models.TextField(blank=True)
    streams = models.ManyToManyField(Stream, blank=True, related_name="colleges")

    def __str__(self):
        return self.name

    def primary_nirf_ranking(self):
        """Latest year, then lowest rank, then NIRF_LISTS order. Uses prefetched rankings."""
        rankings = [r for r in self.rankings.all() if r.framework == "NIRF"]
        if not rankings:
            return None
        return min(rankings, key=lambda r: (-r.year, r.rank, NIRF_LISTS.index(r.list_name)))


class CollegeSource(models.Model):
    college = models.ForeignKey(College, on_delete=models.CASCADE, related_name="sources")
    url = models.URLField(max_length=500)
    title = models.CharField(max_length=200, blank=True)
    covers = models.JSONField(default=list)
    checked = models.DateField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["college", "url"], name="unique_college_source_url"),
        ]

    def __str__(self):
        return f"{self.college} - {self.url}"


class Ranking(models.Model):
    college = models.ForeignKey(College, on_delete=models.CASCADE, related_name="rankings")
    framework = models.CharField(max_length=10, choices=[("NIRF", "NIRF")], default="NIRF")
    list_name = models.CharField(max_length=20, choices=as_choices(NIRF_LISTS))
    year = models.PositiveSmallIntegerField()
    rank = models.PositiveIntegerField()
    source_url = models.URLField(max_length=500)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["college", "framework", "list_name", "year"],
                name="unique_ranking_per_list_year",
            ),
        ]

    def __str__(self):
        return f"{self.college} - {self.framework} {self.list_name} {self.year}: {self.rank}"


class Course(models.Model):
    college = models.ForeignKey(College, on_delete=models.CASCADE, related_name='courses')
    name = models.CharField(max_length=200)
    duration_years = models.DecimalField(max_digits=3, decimal_places=1, null=True, blank=True)
    seats = models.PositiveIntegerField(null=True, blank=True)
    seats_academic_year = models.CharField(max_length=9, blank=True)
    eligibility = models.CharField(max_length=255, blank=True)
    exams_accepted = models.ManyToManyField(Exam, blank=True, related_name="courses")
    fee_amount = models.PositiveIntegerField(null=True, blank=True)
    fee_period = models.CharField(max_length=20, blank=True, choices=as_choices(FEE_PERIODS))
    fee_academic_year = models.CharField(max_length=9, blank=True)
    fee_source_url = models.URLField(max_length=500, blank=True)
    fee_checked = models.DateField(null=True, blank=True)
    source_url = models.URLField(max_length=500, blank=True)
    checked = models.DateField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["college", "name"], name="unique_course_name_per_college"),
        ]

    def __str__(self):
        return self.name


class Cutoff(models.Model):
    college = models.ForeignKey(College, on_delete=models.CASCADE, related_name="cutoffs")
    course = models.ForeignKey(Course, null=True, blank=True, on_delete=models.CASCADE, related_name="cutoffs")
    counselling = models.CharField(max_length=10, choices=as_choices(COUNSELLINGS))
    exam = models.ForeignKey(Exam, on_delete=models.PROTECT, related_name="cutoffs")
    year = models.PositiveSmallIntegerField()
    round = models.PositiveSmallIntegerField()
    quota = models.CharField(max_length=2, choices=as_choices(QUOTAS))
    seat_type = models.CharField(max_length=20, choices=as_choices(SEAT_TYPES))
    gender_pool = models.CharField(max_length=20, choices=as_choices(GENDER_POOLS))
    opening_rank = models.PositiveIntegerField()
    closing_rank = models.PositiveIntegerField()
    preparatory = models.BooleanField(default=False)
    source_url = models.URLField(max_length=500)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["college", "course", "counselling", "year", "round", "quota", "seat_type", "gender_pool"],
                name="unique_cutoff_key",
            ),
        ]

    def __str__(self):
        return f"{self.college} {self.counselling} {self.year} R{self.round} {self.seat_type}"


class Lead(models.Model):
    name = models.CharField(max_length=100)
    phone = models.CharField(max_length=15)
    email = models.EmailField(blank=True, null=True)
    college_name = models.CharField(max_length=255) # We store the college they applied for
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.name} - {self.phone}"

class Scholarship(models.Model):
    name = models.CharField(max_length=200)
    eligible_category = models.CharField(max_length=50, help_text="e.g. SC, ST, OBC, All")
    max_income = models.IntegerField(help_text="Maximum annual family income in INR")
    state = models.CharField(max_length=100, help_text="Domicile State or 'All'")
    amount = models.CharField(max_length=100, help_text="e.g. ₹30,000/year or Full Fee")

    def __str__(self):
        return self.name

class CollegeOutcome(models.Model):
    college = models.OneToOneField(College, on_delete=models.CASCADE, related_name='outcome')
    alumni_audited_count = models.IntegerField(default=0)
    open_to_work_percent = models.DecimalField(max_digits=5, decimal_places=2)
    avg_tenure_months = models.DecimalField(max_digits=4, decimal_places=1)
    top_employers = models.JSONField(default=list) # List of dicts
    risk_score = models.IntegerField(default=0)
    last_updated = models.DateTimeField(auto_now=True)

class Alumni(models.Model):
    college = models.ForeignKey(College, on_delete=models.CASCADE, related_name='alumni')
    name = models.CharField(max_length=100)
    course_name = models.CharField(max_length=100, help_text="e.g. B.Tech CS")
    passout_year = models.IntegerField()
    
    # The Hometown Engine Fields (Indexed for speed)
    hometown_city = models.CharField(max_length=100, db_index=True)
    hometown_state = models.CharField(max_length=100, db_index=True)
    
    # Private info for the connection
    whatsapp_number = models.CharField(max_length=15) 
    is_verified = models.BooleanField(default=False)
    
    def __str__(self):
        return f"{self.name} from {self.hometown_city}"

    def __str__(self):
        return f"Outcome for {self.college.name}"
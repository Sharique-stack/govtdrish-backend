from django.contrib import admin

from .models import (
    Alumni, College, CollegeFact, CollegeOutcome, CollegePhoto, CollegeSource, Course, Cutoff,
    Exam, Lead, Placement, Ranking, Scholarship, Stream,
)

# Existing registrations...
admin.site.register(Lead)
admin.site.register(Scholarship)


class CollegeSourceInline(admin.TabularInline):
    model = CollegeSource
    extra = 0


class RankingInline(admin.TabularInline):
    model = Ranking
    extra = 0


class CollegePhotoInline(admin.StackedInline):
    model = CollegePhoto
    extra = 0


class PlacementInline(admin.TabularInline):
    model = Placement
    extra = 0


class CollegeFactInline(admin.TabularInline):
    model = CollegeFact
    extra = 0


class CourseInline(admin.TabularInline):
    model = Course
    extra = 1


@admin.register(College)
class CollegeAdmin(admin.ModelAdmin):
    list_display = ('name', 'city', 'district', 'state', 'ownership_type', 'institution_type')
    list_filter = ('state', 'ownership_type', 'institution_type', 'streams')
    search_fields = ('name', 'city', 'district', 'slug')
    filter_horizontal = ('streams',)
    prepopulated_fields = {'slug': ('name',)}
    inlines = [CollegeSourceInline, RankingInline, CourseInline, CollegePhotoInline, PlacementInline, CollegeFactInline]


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    filter_horizontal = ('exams_accepted',)
    raw_id_fields = ('college',)


@admin.register(Cutoff)
class CutoffAdmin(admin.ModelAdmin):
    list_display = ('college', 'course', 'year', 'round', 'quota', 'seat_type', 'gender_pool', 'closing_rank')
    list_filter = ('counselling', 'year', 'round', 'quota', 'seat_type', 'gender_pool')
    search_fields = ('college__name', 'course__name')
    raw_id_fields = ('college', 'course')


@admin.register(Ranking)
class RankingAdmin(admin.ModelAdmin):
    list_display = ('college', 'framework', 'list_name', 'year', 'rank')
    list_filter = ('framework', 'list_name', 'year')
    search_fields = ('college__name',)
    raw_id_fields = ('college',)


@admin.register(Stream)
class StreamAdmin(admin.ModelAdmin):
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Exam)
class ExamAdmin(admin.ModelAdmin):
    prepopulated_fields = {'slug': ('short_name',)}


# --- NEW: Register the Detective Model ---
@admin.register(CollegeOutcome)
class CollegeOutcomeAdmin(admin.ModelAdmin):
    list_display = ('college', 'risk_score', 'open_to_work_percent', 'last_updated')
    search_fields = ('college__name',)


@admin.register(Alumni)
class AlumniAdmin(admin.ModelAdmin):
    list_display = ('name', 'college', 'hometown_city', 'hometown_state', 'is_verified')
    list_filter = ('hometown_state', 'is_verified')
    search_fields = ('name', 'hometown_city', 'college__name')

from rest_framework import serializers
from .models import College, CollegeSource, Course, Lead, Ranking, Scholarship, CollegeFact, CollegeOutcome, CollegePhoto, Alumni, Placement
from .queries import ranked_colleges

class CourseSerializer(serializers.ModelSerializer):
    exams_accepted = serializers.SlugRelatedField(many=True, read_only=True, slug_field="short_name")
    duration_years = serializers.DecimalField(max_digits=3, decimal_places=1, coerce_to_string=False, read_only=True)
    total_fees = serializers.SerializerMethodField()

    def get_total_fees(self, obj):
        return obj.fee_amount if obj.fee_period == "whole programme" else None

    class Meta:
        model = Course
        fields = [
            'id', 'name', 'duration_years', 'seats', 'seats_academic_year', 'eligibility',
            'exams_accepted', 'fee_amount', 'fee_period', 'fee_academic_year', 'fee_source_url',
            'total_fees',
        ]

class CollegeSourceSerializer(serializers.ModelSerializer):
    class Meta:
        model = CollegeSource
        fields = ['url', 'title', 'covers', 'checked']

class RankingSerializer(serializers.ModelSerializer):
    list = serializers.CharField(source='list_name', read_only=True)

    class Meta:
        model = Ranking
        fields = ['framework', 'list', 'year', 'rank', 'source_url']

class CollegePhotoSerializer(serializers.ModelSerializer):
    class Meta:
        model = CollegePhoto
        fields = ['image_url', 'page_url', 'caption', 'credit', 'licence', 'licence_url']

class PlacementSerializer(serializers.ModelSerializer):
    list = serializers.CharField(source='list_name', read_only=True)

    class Meta:
        model = Placement
        fields = ['list', 'programme', 'academic_year', 'graduated', 'placed', 'higher_studies',
                  'median_salary', 'source_url', 'checked']

class CollegeFactSerializer(serializers.ModelSerializer):
    class Meta:
        model = CollegeFact
        fields = ['kind', 'value', 'academic_year', 'source_url', 'checked']

class CollegeOutcomeSerializer(serializers.ModelSerializer):
    class Meta:
        model = CollegeOutcome
        fields = ['alumni_audited_count', 'open_to_work_percent', 'avg_tenure_months', 'top_employers', 'risk_score']

class AlumniSerializer(serializers.ModelSerializer):
    class Meta:
        model = Alumni
        fields = ['id', 'name', 'course_name', 'passout_year', 'hometown_city']

class CollegeListSerializer(serializers.ModelSerializer):
    streams = serializers.SlugRelatedField(many=True, read_only=True, slug_field="name")
    nirf_rank = serializers.SerializerMethodField()
    nirf_list = serializers.SerializerMethodField()
    nirf_year = serializers.SerializerMethodField()
    has_cutoffs = serializers.SerializerMethodField()

    def _primary(self, obj, attr):
        ranking = obj.primary_nirf_ranking()
        return getattr(ranking, attr) if ranking else None

    def get_nirf_rank(self, obj):
        return self._primary(obj, 'rank')

    def get_nirf_list(self, obj):
        return self._primary(obj, 'list_name')

    def get_nirf_year(self, obj):
        return self._primary(obj, 'year')

    def get_has_cutoffs(self, obj):
        annotated = getattr(obj, 'has_cutoffs', None)
        return annotated if annotated is not None else obj.cutoffs.exists()

    class Meta:
        model = College
        fields = [
            'id', 'name', 'slug', 'city', 'district', 'state', 'ownership_type', 'institution_type',
            'estd_year', 'streams', 'nirf_rank', 'nirf_list', 'nirf_year', 'has_cutoffs',
        ]

class CollegeDetailSerializer(CollegeListSerializer):
    courses = CourseSerializer(many=True, read_only=True)
    outcome = CollegeOutcomeSerializer(read_only=True)
    sources = CollegeSourceSerializer(many=True, read_only=True)
    rankings = RankingSerializer(many=True, read_only=True)
    photos = CollegePhotoSerializer(many=True, read_only=True)
    placements = PlacementSerializer(many=True, read_only=True)
    facts = CollegeFactSerializer(many=True, read_only=True)
    related_colleges = serializers.SerializerMethodField()
    cutoff_rank = serializers.SerializerMethodField()  # always null

    class Meta(CollegeListSerializer.Meta):
        fields = CollegeListSerializer.Meta.fields + [
            'website', 'description', 'sources', 'rankings', 'cutoff_rank',
            'courses', 'photos', 'placements', 'facts', 'outcome', 'related_colleges',
        ]

    def get_cutoff_rank(self, obj):
        return None

    def get_related_colleges(self, obj):
        # Find 3 other colleges in the same state
        related = ranked_colleges(
            College.objects.filter(state=obj.state).exclude(id=obj.id).prefetch_related('rankings', 'streams')
        )[:3]
        return CollegeListSerializer(related, many=True).data

class LeadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Lead
        fields = '__all__'

class ScholarshipSerializer(serializers.ModelSerializer):
    class Meta:
        model = Scholarship
        fields = '__all__'
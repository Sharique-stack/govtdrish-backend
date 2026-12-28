from rest_framework import mixins, permissions, viewsets
from rest_framework.decorators import action
from rest_framework.views import APIView
from rest_framework.response import Response
from django.db.models import Count, Q, Prefetch
from .choices import GENDER_POOLS, QUOTAS, SEAT_TYPES
from .models import College
from .models import College, Course, Lead, Scholarship, Alumni, Stream
from .pagination import CollegePagination
from .queries import ranked_colleges
from .serializers import (
    CollegeListSerializer, 
    CollegeDetailSerializer, 
    LeadSerializer, 
    ScholarshipSerializer,
    AlumniSerializer
)

class LeadViewSet(mixins.CreateModelMixin, viewsets.GenericViewSet):
    """Public lead form endpoint: submit only. Staff read leads in Django admin."""
    queryset = Lead.objects.all()
    serializer_class = LeadSerializer
    permission_classes = [permissions.AllowAny]  # the public form must still be able to submit

class CollegeViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = College.objects.all()
    lookup_field = 'slug'
    pagination_class = CollegePagination

    def get_queryset(self):
        queryset = ranked_colleges(College.objects.prefetch_related('rankings', 'streams'))
        if self.action == 'list':
            queryset = self.filter_colleges(queryset)
        if self.action == 'retrieve':
            queryset = queryset.prefetch_related(
                'sources',
                'photos', 'placements', 'facts',
                Prefetch('courses', queryset=Course.objects.prefetch_related('exams_accepted')),
            )
        return queryset

    def filter_colleges(self, queryset):
        params = self.request.query_params
        if stream := params.get('stream', '').strip():
            queryset = queryset.filter(streams__name__iexact=stream)
        if state := params.get('state', '').strip():
            queryset = queryset.filter(state__iexact=state)
        if ownership := params.get('ownership', '').strip():
            queryset = queryset.filter(ownership_type__iexact=ownership)
        if text := params.get('q', '').strip()[:100]:
            queryset = queryset.filter(
                Q(name__icontains=text) | Q(city__icontains=text) | Q(district__icontains=text) | Q(state__icontains=text) | Q(slug__icontains=text)
            )
        return queryset.distinct()

    @action(detail=False, url_path='facets')
    def facets(self, request):
        def counted(field):
            rows = College.objects.exclude(**{field: ''}).values(field).annotate(count=Count('id')).order_by(field)
            return [{'name': row[field], 'count': row['count']} for row in rows]

        streams = Stream.objects.annotate(count=Count('colleges')).order_by('name')
        return Response({
            'states': counted('state'),
            'ownerships': counted('ownership_type'),
            'streams': [{'name': s.name, 'count': s.count} for s in streams],
        })

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return CollegeDetailSerializer
        return CollegeListSerializer

    @action(detail=True, url_path='cutoffs')
    def cutoffs(self, request, slug=None):
        college = self.get_object()
        params = request.query_params
        filters = {}
        for name, allowed in (('quota', QUOTAS), ('seat_type', SEAT_TYPES), ('gender_pool', GENDER_POOLS)):
            value = params.get(name)
            if value is None:
                continue
            if value not in allowed:
                return Response({'detail': f'Unknown {name}: {value}'}, status=400)
            filters[name] = value
        for name in ('year', 'round'):
            value = params.get(name)
            if value is None:
                continue
            try:
                filters[name] = int(value)
            except ValueError:
                return Response({'detail': f'{name} must be an integer'}, status=400)

        rows = (
            college.cutoffs.filter(**filters)
            .select_related('course', 'exam')
            .order_by('course__name', 'quota', 'seat_type', 'gender_pool')
        )
        return Response([
            {
                'course': row.course.name if row.course else None,
                'exam': row.exam.short_name,
                'counselling': row.counselling,
                'year': row.year,
                'round': row.round,
                'quota': row.quota,
                'seat_type': row.seat_type,
                'gender_pool': row.gender_pool,
                'opening_rank': row.opening_rank,
                'closing_rank': row.closing_rank,
                'preparatory': row.preparatory,
                'source_url': row.source_url,
            }
            for row in rows
        ])

class ScholarshipViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Scholarship.objects.all()
    serializer_class = ScholarshipSerializer

class HometownAlumniView(APIView):
    """
    Finds alumni from the same city/state as the user.
    """
    def get(self, request, college_id):
        user_city = request.query_params.get('city', '').strip()
        user_state = request.query_params.get('state', '').strip()

        # Base query: Verified alumni from this college
        queryset = Alumni.objects.filter(college_id=college_id, is_verified=True)
        
        # 1. Exact City Match
        city_matches = queryset.filter(hometown_city__iexact=user_city)
        
        if city_matches.exists():
            count = city_matches.count()
            top_profiles = city_matches[:3]
            match_type = "City"
        else:
            # 2. State Fallback
            state_matches = queryset.filter(hometown_state__iexact=user_state)
            count = state_matches.count()
            top_profiles = state_matches[:3]
            match_type = "State"

        data = {
            "count": count,
            "match_type": match_type,
            "profiles": AlumniSerializer(top_profiles, many=True).data
        }
        return Response(data)

class VoiceCounselorView(APIView):
    def post(self, request):
        query_text = request.data.get('text', '').lower()
        print(f"🎤 Voice Query: {query_text}")

        # 1. Detect Intent: Search
        # Simple keyword matching for MVP (Llama 3 would go here in Production)
        response_text = ""
        results = []

        if 'college' in query_text or 'institute' in query_text or 'best' in query_text:
            # Check for State names in the query
            states = ['Bihar', 'Karnataka', 'Delhi', 'Maharashtra', 'Uttar Pradesh']
            detected_state = next((state for state in states if state.lower() in query_text), None)

            if detected_state:
                # Find colleges in that state
                colleges = list(ranked_colleges(
                    College.objects.filter(state__iexact=detected_state).prefetch_related('rankings')
                )[:3])
                if colleges:
                    response_text = f"Mujhe {detected_state} mein ye {len(colleges)} colleges mile hain. Sabse top par {colleges[0].name} hai."
                    # Serialize data for the "Visual Card"
                    results = [
                        {
                            "name": c.name, "city": c.city, "slug": c.slug,
                            "rank": c.primary_nirf_ranking().rank if c.primary_nirf_ranking() else None,
                        }
                        for c in colleges
                    ]
                else:
                    response_text = f"Maaf kijiye, mujhe {detected_state} mein abhi koi college nahi mila."
            else:
                response_text = "Aap kis state mein college dhundh rahe hain? Bihar ya Delhi?"
        
        elif 'fees' in query_text or 'paise' in query_text:
            response_text = "Fees ki jaankari ke liye mujhe college ka naam batayein."
        
        else:
            response_text = "Namaste! Main Govt Drish assistant hoon. Aap mujhse colleges ya scholarships ke baare mein pooch sakte hain."

        return Response({
            "reply": response_text,
            "data": results,
            "action": "show_results" if results else "ask_details"
        })
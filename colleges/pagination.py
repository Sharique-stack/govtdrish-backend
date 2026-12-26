from rest_framework.pagination import PageNumberPagination


class CollegePagination(PageNumberPagination):
    """Pages only when the caller asks (?page= or ?page_size=); otherwise the plain list, as before."""
    page_size = 24
    page_size_query_param = "page_size"
    max_page_size = 100

    def paginate_queryset(self, queryset, request, view=None):
        if "page" not in request.query_params and "page_size" not in request.query_params:
            return None
        return super().paginate_queryset(queryset, request, view)

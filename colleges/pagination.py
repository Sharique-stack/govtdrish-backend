from rest_framework.pagination import PageNumberPagination


class CollegePagination(PageNumberPagination):
    """Always paged: 24 to a page unless ?page_size= asks for up to 100."""
    page_size = 24
    page_size_query_param = "page_size"
    max_page_size = 100

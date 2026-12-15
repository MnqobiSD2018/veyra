from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    """`?page=2&page_size=48`. Page size is capped so one request cannot pull a whole table."""

    page_size_query_param = "page_size"
    max_page_size = 100

from rest_framework.pagination import PageNumberPagination


class CrimePagination(PageNumberPagination):
    page_size = 100
    page_size_query_param = "page_size"
    max_page_size = 1000

    def paginate_queryset(self, queryset, request, view=None):
        # page_size=all returns the full filtered set as a plain list (used by the map)
        if request.query_params.get(self.page_size_query_param) == "all":
            return None
        return super().paginate_queryset(queryset, request, view)

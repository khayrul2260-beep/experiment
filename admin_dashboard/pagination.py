from django.core.paginator import Paginator


def paginate_queryset(request, queryset, per_page=20):

    paginator = Paginator(queryset, per_page)

    page_number = request.GET.get("page")
    page_obj = paginator.get_page(page_number)

    query_params = request.GET.copy()
    query_params.pop("page", None)

    current_page = page_obj.number
    total_pages = paginator.num_pages

    page_numbers = []

    for number in range(1, total_pages + 1):

        if (
            number == 1
            or number == total_pages
            or current_page - 1 <= number <= current_page + 1
        ):
            page_numbers.append(number)

        elif not page_numbers or page_numbers[-1] != "...":
            page_numbers.append("...")

    return {
        "page_obj": page_obj,
        "query_string": query_params.urlencode(),
        "page_numbers": page_numbers,
    }
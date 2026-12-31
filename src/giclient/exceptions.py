""" Errors raised by the library itself (HTTP errors are raised by httpx). """


class SearchResultLimitError(ValueError):
    """ A document search would reach past the API's result limit (`MAX_SEARCH_RESULTS`).

    Narrow the search, for example by splitting the date range with `fromDate` / `toDate`.

    Attributes
    ----------
    requested : int
        How many results deep the search would have to go: the search's total for `get_all=True`,
        or `page * pageSize` for a single page.
    limit : int
        The deepest result the API will return.
    """

    def __init__(self, requested: int, limit: int) -> None:
        self.requested = requested
        self.limit = limit
        super().__init__(
            f"This search reaches result {requested:,}, but Green Invoice only serves the first {limit:,} results "
            "of a document search. Narrow the search, for example by splitting the date range (fromDate/toDate).")

from typing import List, TypedDict

class Query(TypedDict):
    Text: str
    Alias: str

class QueriesObject(TypedDict):
    Queries: List[Query]

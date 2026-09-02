from rest_framework import pagination
from rest_framework.pagination import PageNumberPagination


class ProductPaginator(pagination.PageNumberPagination):
    page_size = 3

class EventPaginator(pagination.PageNumberPagination):
    page_size = 5

class OrderPaginator(pagination.PageNumberPagination):
    page_size = 5

class CartItemPaginator(pagination.PageNumberPagination):
    page_size = 5
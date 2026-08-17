from django.urls import path, include
from rest_framework.routers import DefaultRouter
from . import views
from .admin import admin_site
r = DefaultRouter()
r.register('categories', views.CategoryViewSet)
r.register('users', views.UserViewSet,basename='users')
r.register('farmers', views.FarmerViewSet)
r.register('companies', views.CompanyViewSet)
r.register('stores', views.StoreViewSet)
r.register('fields', views.FieldViewSet)
r.register('cropseasons', views.CropSeasonViewSet)
r.register('dailytasks', views.DailyTaskViewSet)
r.register('products', views.ProductViewSet)
r.register('events', views.EventViewSet)
r.register('orders', views.OrderViewSet)
r.register('webhooks', views.WebhookViewSet,basename='webhooks')
r.register('harvests', views.HarvestViewSet,basename='harvests')
r.register('ricevarieties', views.RiceVarietyViewSet)
r.register('standardprocess', views.StandardProcessViewSet)
r.register('provinces', views.ProvinceViewSet)
r.register('communes', views.CommuneViewSet)
r.register('expenses', views.ExpenseViewSet)
r.register('banks', views.BankViewSet)
r.register('carts', views.CartItemViewSet,basename='carts')
urlpatterns = [
    path('',include(r.urls)),
]
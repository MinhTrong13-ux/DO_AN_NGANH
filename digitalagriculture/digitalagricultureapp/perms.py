from django.shortcuts import get_object_or_404
from rest_framework import permissions
from rest_framework.permissions import SAFE_METHODS
from .models import Field


class IsFarmer(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and hasattr(request.user, 'farmer'))


class IsFieldOwner(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and hasattr(request.user, 'farmer'))

    def has_object_permission(self, request, view, obj):
        return obj.farmer == request.user.farmer


class IsCropOwner(permissions.BasePermission):
    def has_permission(self, request, view):
        is_farmer = bool(request.user and request.user.is_authenticated and hasattr(request.user, 'farmer'))
        if not is_farmer:
            return False
        if view.action == 'create':
            field_id = request.data.get('field')
            crop_season_id = request.data.get('crop_season')
            if field_id:
                field = get_object_or_404(Field, pk=field_id)
                return field.farmer == request.user.farmer
            elif crop_season_id:
                from .models import CropSeason
                crop_season = get_object_or_404(CropSeason, pk=crop_season_id)
                return crop_season.field.farmer == request.user.farmer

        return True

    def has_object_permission(self, request, view, obj):
        if hasattr(obj, 'field'):
            return obj.field.farmer == request.user.farmer
        if hasattr(obj, 'crop_season'):
            return obj.crop_season.field.farmer == request.user.farmer
        return False

class IsVerifiedCompany(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and hasattr(request.user,
                                                                               'company') and request.user.company.is_verified)

class IsVerifiedStore(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and hasattr(request.user,
                                                                               'store') and request.user.store.is_verified)

class IsProductOwnerAndVerified(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and hasattr(request.user,
                                                                               'store') and request.user.store.is_verified)
    def has_object_permission(self, request, view, obj):
        return request.user.is_staff or (obj.store == request.user.store)

class IsEventOwnerAndVerified(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and hasattr(request.user,
                                                                             'company') and request.user.company.is_verified)
    def has_object_permission(self, request, view, obj):
        return request.user.is_staff or (obj.company == request.user.company)

class IsTaskOwner(permissions.BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and hasattr(request.user, 'farmer'))
    def has_object_permission(self, request, view, obj):
        return obj.crop_season.field.farmer == request.user.farmer

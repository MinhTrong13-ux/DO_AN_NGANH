import cloudinary
from django.db import transaction
from django.shortcuts import render, get_object_or_404
from  django.http import HttpResponse
from rest_framework import viewsets, generics, permissions, serializers, status, mixins
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError, PermissionDenied
from rest_framework.parsers import MultiPartParser, JSONParser
from rest_framework.viewsets import ViewSet
from rest_framework.response import Response
from . import perms,serializers
from .models import Category, Farmer, Company, Store, Field, CropSeason, DailyTask, StandardProcess
from .serializers import CropSeasonSerializer, DailyTaskSerializer


# Create your views here.
class CategoryViewSet(viewsets.ViewSet,generics.ListAPIView,generics.DestroyAPIView):
    queryset = Category.objects.all()
    serializer_class =serializers.CategorySerializer

    def get_permissions(self):
        if self.action in ['create_category','update_category','destroy']:
            return [perms.IsStore()]
        return [permissions.AllowAny()]
    @action(methods=['post'], detail=False, url_path='create')
    def create_category(self, request):
        s = serializers.CategorySerializer(data=request.data)
        s.is_valid(raise_exception=True)
        category = s.save(active = True)
        return Response(serializers.CategorySerializer(category).data,status = status.HTTP_201_CREATED)

    @action(methods=['put'], detail=True, url_path='update')
    def update_category(self, request, pk):
        try:
            category = Category.objects.get(pk=pk)
        except Category.DoesNotExist:
            return Response(
                {'message': 'Không tìm thấy danh mục!'},
                status=status.HTTP_404_NOT_FOUND
            )
        s = serializers.CategorySerializer(category,data=request.data)
        s.is_valid(raise_exception=True)
        category = s.save(active = True)
        return Response(serializers.CategorySerializer(category).data,status=status.HTTP_200_OK)

    def perform_destroy(self, instance):
        instance.delete()

class FarmerViewSet(viewsets.GenericViewSet, mixins.CreateModelMixin):
    queryset = Farmer.objects.filter(is_active=True)
    serializer_class = serializers.FarmerSerializer

class CompanyViewSet(viewsets.GenericViewSet, mixins.CreateModelMixin):
    queryset = Company.objects.filter(is_active=True, is_verified=True)
    serializer_class = serializers.CompanySerializer

class StoreViewSet(viewsets.GenericViewSet, mixins.CreateModelMixin):
    queryset = Store.objects.filter(is_active=True, is_verified=True)
    serializer_class = serializers.StoreSerializer


class FieldViewSet(viewsets.ViewSet, generics.ListAPIView, generics.RetrieveAPIView, generics.DestroyAPIView):
    queryset = Field.objects.filter(active=True)
    serializer_class = serializers.FieldSerializer
    parser_classes = (MultiPartParser,JSONParser)

    def get_permissions(self):
        if self.action in ['create_field']:
            return [perms.IsFarmer()]
        if self.action in ['update_field','destroy']:
            return [perms.IsFieldOwner()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        if not user.is_authenticated or not hasattr(user, 'farmer'):
            return Field.objects.none()
        return Field.objects.filter(farmer=user.farmer, active=True)
    @action(methods=['post'], detail=False, url_path='create')
    def create_field(self, request):
        s = serializers.FieldSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        field = s.save(farmer=request.user.farmer)
        return Response(serializers.FieldSerializer(field).data,status = status.HTTP_201_CREATED)
    @action(methods=['put','patch'], detail=True, url_path='update')
    def update_field(self, request, pk=None):
        field = self.get_object()
        is_partial = request.method == 'PATCH'
        s = serializers.FieldSerializer(field,data=request.data,partial=is_partial)
        s.is_valid(raise_exception=True)
        field_update = s.save(farmer=request.user.farmer)
        return Response(serializers.FieldSerializer(field_update).data,status = status.HTTP_200_OK)
    def perform_destroy(self, instance):
        if instance.image:
            cloudinary.uploader.destroy(instance.image.public_id)
        instance.active = False
        instance.save()


class CropSeasonViewSet(viewsets.GenericViewSet, generics.ListAPIView,generics.DestroyAPIView):
    serializer_class = CropSeasonSerializer
    queryset = CropSeason.objects.filter(active=True)
    parser_classes = (MultiPartParser,JSONParser)
    def get_queryset(self):
        user = self.request.user
        if user and user.is_authenticated and hasattr(user, 'farmer'):
            return CropSeason.objects.filter(field__farmer=user.farmer)
        return CropSeason.objects.none()
    def get_permissions(self):
        return [perms.IsCropOwner()]

    @action(methods=['post'], detail=False, url_path='create')
    def create_season(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(methods=['put', 'patch'], detail=True, url_path='update')
    def update_season(self, request, pk=None):
        instance = self.get_object()
        is_partial = request.method == 'PATCH'
        serializer = self.get_serializer(instance, data=request.data, partial=is_partial)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)

    @action(methods=['post'], detail=True, url_path='generate-tasks')
    def generate_tasks(self, request, pk=None):
        crop_season = self.get_object()
        if not crop_season.sowing_days or not crop_season.rice_variety:
            return Response({"error": "Vụ mùa chưa được cấu hình ngày gieo sạ hoặc giống lúa."},status=status.HTTP_400_BAD_REQUEST)

        standard_processes = StandardProcess.objects.filter(rice_variety=crop_season.rice_variety)
        if not standard_processes.exists():
            return Response(
                {"error": "Không tìm thấy quy trình chuẩn nào cho giống lúa của vụ mùa này."},
                status=status.HTTP_404_NOT_FOUND
            )
        with transaction.atomic():
            DailyTask.objects.filter(crop_season=crop_season, status='PENDING').delete()
            generated_tasks_data = []
            for process in standard_processes:
                task_raw_data = {
                    "crop_season": crop_season.id,
                    "standard_process": process.pk,
                    "status": "PENDING"
                }
                task_serializer = DailyTaskSerializer(data=task_raw_data)
                task_serializer.is_valid(raise_exception=True)
                task_serializer.save()
                generated_tasks_data.append(task_serializer.data)
        return Response({
            "success": True,
            "message": f"Đã tự động sinh {len(generated_tasks_data)} nhiệm vụ chăm sóc.",
            "tasks": generated_tasks_data
        }, status=status.HTTP_201_CREATED)

    def perform_destroy(self, instance):
        instance.active = False
        instance.save()

class DailyTaskViewSet(viewsets.GenericViewSet,generics.ListAPIView,generics.DestroyAPIView):
    queryset = DailyTask.objects.all()
    serializer_class = serializers.DailyTaskSerializer
    parser_classes = (MultiPartParser,JSONParser)

    def get_queryset(self):
        user = self.request.user
        if user and user.is_authenticated and hasattr(user, 'farmer'):
            return DailyTask.objects.filter(crop_season__field__farmer=user.farmer)
        return DailyTask.objects.none()

    def get_permissions(self):
        return [perms.IsTaskOwner()]
    @action(methods=['put', 'patch'], detail=True, url_path='update')
    def update_dailytask(self, request, pk=None):
        instance = self.get_object()
        is_partial = request.method == 'PATCH'
        serializer = self.get_serializer(instance, data=request.data, partial=is_partial)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data,status = status.HTTP_200_OK)


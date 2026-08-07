import re
from decimal import Decimal, InvalidOperation

import cloudinary
import cloudinary.uploader
from django.db import transaction
from rest_framework import viewsets, generics, permissions, serializers, status, mixins, filters
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError, PermissionDenied
from rest_framework.parsers import MultiPartParser, JSONParser
from rest_framework.response import Response
from . import perms, serializers, paginators
from .models import Category, Farmer, Company, Store, Field, CropSeason, DailyTask, StandardProcess, Product, Event, \
    Order, OrderItem, Expense, DebtTransaction, DebtBalance, Harvest, RiceVariety, Commune, Province
from .utils import generate_vietqr_url, get_expense_category, generate_standard_process


class CategoryViewSet(viewsets.ViewSet,generics.ListAPIView,generics.DestroyAPIView):
    queryset = Category.objects.all()
    serializer_class =serializers.CategorySerializer

    def get_permissions(self):
        if self.action in ['create_category','update_category','destroy']:
            return [perms.IsVerifiedStore()]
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


class UserViewSet(viewsets.GenericViewSet):
    permission_classes = [permissions.IsAuthenticated]
    @action(methods=['get'], detail=False, url_path='me')
    def me(self, request):
        user = request.user
        if hasattr(user, 'farmer'):
            serializer = serializers.FarmerSerializer(user.farmer, context={'request': request})
        elif hasattr(user, 'company'):
            serializer = serializers.CompanySerializer(user.company, context={'request': request})
        elif hasattr(user, 'store'):
            serializer = serializers.StoreSerializer(user.store, context={'request': request})
        else:
            serializer = serializers.BaseUserSerializer(user, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)
class BaseUserViewSet(viewsets.GenericViewSet,mixins.CreateModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,mixins.DestroyModelMixin):
    def get_permissions(self):
        if self.action == 'create':
            return [permissions.AllowAny()]
        return [permissions.IsAuthenticated()]

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save()



    @action(methods=['post'], url_path='change-password', detail=False)
    def change_password(self, request):
        u = request.user
        s = serializers.ChangePasswordSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        if not u.check_password(s.validated_data['old_password']):
            return Response({'error': 'Mật khẩu cũ không đúng'},
                            status=status.HTTP_400_BAD_REQUEST)
        u.set_password(s.validated_data['new_password'])
        u.save()

        return Response({'message': 'Đổi mật khẩu thành công'},
                        status=status.HTTP_200_OK)

class FarmerViewSet(BaseUserViewSet):
    queryset = Farmer.objects.filter(is_active=True)
    serializer_class = serializers.FarmerSerializer

class CompanyViewSet(BaseUserViewSet):
    queryset = Company.objects.filter(is_active=True)
    serializer_class = serializers.CompanySerializer

class StoreViewSet(BaseUserViewSet):
    queryset = Store.objects.filter(is_active=True)
    serializer_class = serializers.StoreSerializer


class FieldViewSet(viewsets.ViewSet, generics.ListAPIView, generics.RetrieveAPIView, generics.DestroyAPIView):
    queryset = Field.objects.filter(active=True)
    serializer_class = serializers.FieldSerializer
    parser_classes = (MultiPartParser,JSONParser)
    filter_backends = [filters.SearchFilter]
    search_fields = ['field_name', 'address_detail']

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
    serializer_class = serializers.CropSeasonSerializer
    queryset = CropSeason.objects.filter(active=True)
    parser_classes = (MultiPartParser,JSONParser)
    filter_backends = [filters.SearchFilter]
    search_fields = ['rice_variety__name','sowing_days']

    def get_queryset(self):
        user = self.request.user
        if user and user.is_authenticated and hasattr(user, 'farmer'):
            queryset = CropSeason.objects.filter(field__farmer=user.farmer)
        else:
            queryset = CropSeason.objects.none()
        field_id = self.request.query_params.get('field_id', None)
        if field_id is not None:
            queryset = queryset.filter(field_id=field_id)
        return queryset.order_by('-created_at')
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
        with transaction.atomic():#dùng để gộp nhiều thao tác cơ sở dữ liệu thành một giao dịch duy nhất (1 là tất cả thành công, 2 là không gì cả)
            DailyTask.objects.filter(crop_season=crop_season, status='PENDING').delete()
            generated_tasks_data = []
            for process in standard_processes:
                task_raw_data = {
                    "crop_season": crop_season.id,
                    "standard_process": process.pk,
                    "status": "PENDING"
                }
                task_serializer = serializers.DailyTaskSerializer(data=task_raw_data)
                task_serializer.is_valid(raise_exception=True)
                task_serializer.save()
                generated_tasks_data.append(task_serializer.data)
        return Response({"success": True,"message": f"Đã tự động sinh {len(generated_tasks_data)} nhiệm vụ chăm sóc.","tasks": generated_tasks_data}, status=status.HTTP_201_CREATED)

    def perform_destroy(self, instance):
        instance.active = False
        instance.save()

class DailyTaskViewSet(viewsets.GenericViewSet,generics.ListAPIView,generics.DestroyAPIView):
    queryset = DailyTask.objects.all()
    serializer_class = serializers.DailyTaskSerializer
    parser_classes = (MultiPartParser,JSONParser)

    def get_serializer_class(self):
        if self.action in ['list', 'retrieve']:
            return serializers.DailyTaskDetailSerializer
        return serializers.DailyTaskSerializer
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

class ProductViewSet(viewsets.GenericViewSet,generics.ListAPIView,generics.DestroyAPIView):
    queryset = Product.objects.filter(active=True)
    serializer_class = serializers.ProductSerializer
    pagination_class = paginators.ProductPaginator
    parser_classes = (MultiPartParser,JSONParser)

    def get_permissions(self):
        if self.action == 'create_product':
            return [perms.IsVerifiedStore()]
        if self.action in ['update_product','destroy','my_products']:
            return [perms.IsProductOwnerAndVerified()]
        return [permissions.IsAuthenticated()]

    @action(methods =['post'],detail = False, url_path='create')
    def create_product(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(store=request.user.store)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(methods=['put', 'patch'], detail=True, url_path='update')
    def update_product(self, request, pk=None):
        instance = self.get_object()
        is_partial = request.method == 'PATCH'
        serializer = self.get_serializer(instance, data=request.data, partial=is_partial)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(methods=['get'], detail=False, url_path='my-products')
    def my_products(self, request):
        queryset = Product.objects.select_related('store').filter(store=request.user)
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def perform_destroy(self, instance):
        instance.active = False
        instance.save()

class EventViewSet(viewsets.GenericViewSet,generics.ListAPIView,generics.DestroyAPIView):
    queryset = Event.objects.filter(active=True)
    serializer_class = serializers.EventSerializer
    parser_classes = (MultiPartParser,JSONParser)
    pagination_class = paginators.EventPaginator

    def get_permissions(self):
        if self.action in ['destroy','my_events','update_event']:
            return [perms.IsEventOwnerAndVerified()]
        if self.action == 'create_event':
            return [perms.IsVerifiedCompany()]
        return [permissions.IsAuthenticated()]

    @action(methods=['post'],detail=False, url_path='create')
    def create_event(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(company=request.user.company)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(methods=['put', 'patch'], detail=True, url_path='update')
    def update_event(self, request, pk=None):
        instance = self.get_object()
        is_partial = request.method == 'PATCH'
        serializer = self.get_serializer(instance, data=request.data, partial=is_partial)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(methods =['get'],detail = False, url_path='my-events')
    def my_events(self, request):
        queryset = Event.objects.select_related('company').filter(company=request.user)
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def perform_destroy(self, instance):
        instance.active = False
        instance.save()

class OrderViewSet(viewsets.GenericViewSet,generics.ListAPIView,generics.DestroyAPIView):
    queryset = Order.objects.filter(active=True)
    serializer_class = serializers.OrderSerializer
    parser_classes = (MultiPartParser,JSONParser)

    def get_permissions(self):
        if self.action == 'create_order':
            return [perms.IsFarmer()]
        if self.action == 'destroy':
            return [permissions.IsAdminUser()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        if not user.is_authenticated:
            return Order.objects.none()
        if hasattr(user,'farmer'):
            return Order.objects.filter(farmer=user.farmer,active=True)
        if hasattr(user,'store'):
            return Order.objects.filter(store = user.store,active=True)
        return Order.objects.none()

    @action(methods=['post'],detail=False, url_path='create')
    def create_order(self, request):
        data = request.data
        store_id = data.get('store_id')
        crop_season_id = data.get('crop_season_id')
        payment_method = data.get('payment_method','cash')
        items = data.get('items',[])

        if not items:
            return Response({'error': 'Đơn hàng không có sản phẩm'}, status=status.HTTP_400_BAD_REQUEST)
        if payment_method == 'banking':
            order_status = 'waiting_payment'
        else:
            order_status = 'confirmed'
        with transaction.atomic():
            order = Order.objects.create(
                farmer=request.user.farmer,
                store_id=store_id,
                crop_season_id=crop_season_id,
                payment_method=payment_method,
                status=order_status,
                total=0
            )

            total_amount = 0
            for item in items:
                product = Product.objects.select_for_update().get(id=item['product_id'])
                qty = int(item['quantity'])

                if product.stock < qty:
                    raise ValidationError(f"Sản phẩm {product.name} chỉ còn {product.stock}.")
                product.stock -= qty
                product.save()
                item_total = product.price * qty
                total_amount += item_total
                OrderItem.objects.create(order=order,product=product,quantity=qty,price=product.price)
            order.total = total_amount
            order.save()

            if payment_method == 'debt':
            # get_or_create: trả về 2 phần thủ tuple là debt_balance (Đối tượng được tìm thấy hoặc tạo mới)
            # và bool (True nếu bản ghi vừa được tạo mới, False nếu bản ghi đã có sẵn, không dùng đến bool nên thay bằng _ để bỏ qua)
                debt_balance, _ = DebtBalance.objects.get_or_create(
                    farmer=request.user.farmer,
                    store_id=store_id,
                    defaults={'total_amount': 0}
                )
                debt_balance.total_amount += order.total
                debt_balance.save()

                DebtTransaction.objects.create(debt_balance=debt_balance,order=order,transaction_type='INCREASE',amount=order.total,
                    note=f"Mua nợ vật tư đơn hàng #{order.id}"
                )
                if crop_season_id:
                    expense_category = get_expense_category(product.category.name)
                    if payment_method == 'debt':
                        payment_status = "Mua nợ"
                    else:
                        payment_status = "Đã thanh toán"
                    Expense.objects.create(
                        crop_season_id=crop_season_id,
                        category=expense_category,
                        amount=item_total,
                        note=f"{payment_status}: {qty} x {product.name} (ĐH #{order.id})"
                    )

            response_data = {"order_id": order.id,"total": total_amount,"status": order.status,"payment_method": payment_method}
            if payment_method == 'banking':
                response_data['qr_url'] = generate_vietqr_url(order)
            return Response(response_data, status=status.HTTP_201_CREATED)


class WebhookViewSet(viewsets.ViewSet):
    permission_classes = [permissions.AllowAny]

    @action(methods=['post'], detail=False, url_path='banking')
    def banking(self, request):
        transactions_data = request.data.get('data', [])

        for txn in transactions_data:
            description = txn.get('description', '').upper()

            try:
                amount = Decimal(str(txn.get('amount', 0)))
            except (InvalidOperation, ValueError):
                continue

            match = re.search(r'DH_(\d+)', description)
            if not match:
                continue

            order_id = match.group(1)
            try:
                with transaction.atomic():
                    order = Order.objects.select_for_update().get(id=order_id, status='waiting_payment')

                    if amount >= Decimal(str(order.total)):
                        order.status = 'confirmed'
                        order.save()

                        if order.crop_season:
                            Expense.objects.create(
                                crop_season=order.crop_season,
                                category='OTHER',
                                amount=order.total,
                                note=f"Thanh toán tự động vật tư ĐH #{order.id}"
                            )
            except Order.DoesNotExist:
                continue
            except Exception:
                continue
        return Response({"error": 0, "message": "Webhook processed successfully"}, status=status.HTTP_200_OK)

class HarvestViewSet(viewsets.GenericViewSet,generics.ListAPIView,generics.DestroyAPIView):
    serializer_class = serializers.HarvestSerializer
    parser_classes = (MultiPartParser,JSONParser)

    def get_queryset(self):
        user = self.request.user
        if user and user.is_authenticated and hasattr(user,'farmer'):
            return Harvest.objects.filter(crop_season__field__farmer=user.farmer)
        return Harvest.objects.none()

    def get_permissions(self):
        return [perms.IsCropOwner()]

    @action(methods=['post'], detail=False, url_path='create')
    def create_harvest(self, request):
        crop_season_id = request.data.get('crop_season')
        if Harvest.objects.filter(crop_season_id=crop_season_id).exists():
            return Response({"error": 'Vụ mùa này đã được ghi nhận số liệu thu hoạch trước đó!'},status.HTTP_400_BAD_REQUEST)
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    @action(methods=['put', 'patch'], detail=True, url_path='update')
    def update_harvest(self, request, pk=None):
        instance = self.get_object()
        is_partial = request.method == 'PATCH'
        serializer = self.get_serializer(instance, data=request.data, partial=is_partial)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    def perform_destroy(self, instance):
        instance.active = False
        instance.save()



class RiceVarietyViewSet(viewsets.ModelViewSet):
    queryset = RiceVariety.objects.all()
    serializer_class = serializers.RiceVarietySerializer

    def get_permissions(self):
        if self.action == 'destroy':
            return [permissions.IsAdminUser()]
        return [permissions.IsAuthenticated()]

    def perform_create(self, serializer):
        rice_variety = serializer.save()
        generate_standard_process(rice_variety)

    def perform_destroy(self, instance):
        instance.active = False
        instance.save()
class StandardProcessViewSet(viewsets.GenericViewSet,mixins.ListModelMixin,mixins.RetrieveModelMixin,mixins.UpdateModelMixin):
    queryset = StandardProcess.objects.all().order_by('day_age')
    serializer_class = serializers.StandardProcessSerializer
    filterset_fields = ['rice_variety']


class ProvinceViewSet(viewsets.ModelViewSet):
    queryset = Province.objects.all()
    serializer_class = serializers.ProvinceSerializer

    def get_permissions(self):
            if self.action in ['list', 'retrieve']:
                return [permissions.AllowAny()]
            return [permissions.IsAdminUser]

class CommuneViewSet(viewsets.ModelViewSet):
    queryset = Commune.objects.all()
    serializer_class = serializers.CommuneSerializer

    def get_permissions(self):
        if self.action in ['list', 'retrieve']:
            return [permissions.AllowAny()]
        return [permissions.IsAdminUser]

    def get_queryset(self):
        queryset = super().get_queryset()
        province_id = self.request.query_params.get('province_id')
        if province_id:
            queryset = queryset.filter(province_id=province_id)
        return queryset

class ExpenseViewSet(viewsets.ModelViewSet):
    queryset = Expense.objects.all()
    serializer_class = serializers.ExpenseSerializer
    parser_classes = (MultiPartParser,JSONParser)

    def get_permissions(self):
        return [perms.IsCropOwner()]
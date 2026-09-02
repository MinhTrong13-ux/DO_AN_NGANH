import re
from datetime import timedelta
from decimal import Decimal, InvalidOperation
import cloudinary
import cloudinary.uploader
import openpyxl
from django.db import transaction
from django.db.models import Q, F
from django.db.models.aggregates import Sum, Count
from django.db.models.functions import TruncMonth
from django.http import HttpResponse
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from openpyxl.utils import get_column_letter
from rest_framework import viewsets, permissions, status, mixins, filters, pagination
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import MultiPartParser, JSONParser
from rest_framework.response import Response
from . import perms, serializers, paginators
from .models import (
    Category, Farmer, Company, Store, Field, CropSeason, DailyTask,
    StandardProcess, Product, Event, Order, OrderItem, Expense,
    DebtTransaction, DebtBalance, Harvest, RiceVariety, Commune,
    Province, BankName, CartItem, Cart, EventRegistration
)
from .paginators import CartItemPaginator
from .utils import generate_vietqr_url, get_expense_category, generate_standard_process
class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Category.objects.all()
    serializer_class = serializers.CategorySerializer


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

    @action(methods=['post'], url_path='change-password', detail=False)
    def change_password(self, request):
        u = request.user
        s = serializers.ChangePasswordSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        if not u.check_password(s.validated_data['old_password']):
            return Response({'error': 'Mật khẩu cũ không đúng'}, status=status.HTTP_400_BAD_REQUEST)
        u.set_password(s.validated_data['new_password'])
        u.save()
        return Response({'message': 'Đổi mật khẩu thành công'}, status=status.HTTP_200_OK)

class BaseUserViewSet(mixins.CreateModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin,
                      mixins.DestroyModelMixin, viewsets.GenericViewSet):
    def get_permissions(self):
        if self.action == 'create':
            return [permissions.AllowAny()]
        return [permissions.IsAuthenticated()]
    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save()

class FarmerViewSet(BaseUserViewSet):
    queryset = Farmer.objects.filter(is_active=True)
    serializer_class = serializers.FarmerSerializer

class CompanyViewSet(BaseUserViewSet):
    queryset = Company.objects.filter(is_active=True)
    serializer_class = serializers.CompanySerializer

class StoreViewSet(BaseUserViewSet):
    queryset = Store.objects.filter(is_active=True)
    serializer_class = serializers.StoreSerializer

    @action(methods=['get'],detail=False, url_path='dashboard',permission_classes = [permissions.IsAuthenticated])
    def dashboard(self, request):
        store = request.user
        raw_data = {
        'total_products': Product.objects.filter(store=store, active=True).count(),
            'total_revenue': Order.objects.filter(store=store).aggregate(
                total=Sum('total')
            )['total'],
        'best_selling_products': OrderItem.objects.filter(product__store=store, product__active=True).values(
    'product__name',
            'product__category__name',
            'product__image'
        ).annotate(
            sold=Sum('quantity'),
            revenue=Sum(F('quantity') * F('price'))
        ).order_by('-sold')[:5],
                'low_stock_alerts': Product.objects.filter(store=store, active=True, stock__lt=10)[:5]
    }
        serializer = serializers.StoreDashboardSerializer(raw_data, context={'request': request})
        return Response(serializer.data, status=status.HTTP_200_OK)

class BankViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = BankName.objects.filter(active=True)
    serializer_class = serializers.BankSerializer
    pagination_class = None

class FieldViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    queryset = Field.objects.filter(active=True)
    serializer_class = serializers.FieldSerializer
    parser_classes = (MultiPartParser, JSONParser)
    filter_backends = [filters.SearchFilter]
    search_fields = ['field_name', 'address_detail']
    def get_permissions(self):
        if self.action == 'create':
            return [perms.IsFarmer()]
        if self.action in ['update', 'partial_update', 'destroy']:
            return [perms.IsFieldOwner()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        if not user.is_authenticated or not hasattr(user, 'farmer'):
            return Field.objects.none()
        return Field.objects.filter(farmer=user.farmer, active=True)

    def create(self, request, *args, **kwargs):
        s = self.get_serializer(data=request.data)
        s.is_valid(raise_exception=True)
        field = s.save(farmer=request.user.farmer)
        return Response(self.get_serializer(field).data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        field = self.get_object()
        is_partial = kwargs.pop('partial', False) or request.method == 'PATCH'
        s = self.get_serializer(field, data=request.data, partial=is_partial)
        s.is_valid(raise_exception=True)
        field_update = s.save(farmer=request.user.farmer)
        return Response(self.get_serializer(field_update).data, status=status.HTTP_200_OK)

    def perform_destroy(self, instance):
        if instance.image:
            cloudinary.uploader.destroy(instance.image.public_id)
        instance.active = False
        instance.save()


class CropSeasonViewSet(mixins.ListModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = serializers.CropSeasonSerializer
    queryset = CropSeason.objects.filter(active=True)
    parser_classes = (MultiPartParser, JSONParser)
    filter_backends = [filters.SearchFilter]
    search_fields = ['rice_variety__name', 'sowing_days']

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
        if self.action in ['create', 'update', 'partial_update', 'destroy', 'generate_tasks']:
            return [perms.IsCropOwner()]
        return [permissions.IsAuthenticated()]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        is_partial = kwargs.pop('partial', False) or request.method == 'PATCH'
        serializer = self.get_serializer(instance, data=request.data, partial=is_partial)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    def perform_destroy(self, instance):
        instance.delete()

    @action(methods=['post'], detail=True, url_path='generate-tasks')
    def generate_tasks(self, request, pk=None):
        crop_season = self.get_object()
        if not crop_season.sowing_days or not crop_season.rice_variety:
            return Response(
                {"error": "Vụ mùa chưa được cấu hình ngày gieo sạ hoặc giống lúa."},
                status=status.HTTP_400_BAD_REQUEST
            )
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
                task_serializer = serializers.DailyTaskSerializer(data=task_raw_data)
                task_serializer.is_valid(raise_exception=True)
                task_serializer.save()
                generated_tasks_data.append(task_serializer.data)
        return Response({
            "success": True,
            "message": f"Đã tự động sinh {len(generated_tasks_data)} nhiệm vụ chăm sóc.",
            "tasks": generated_tasks_data
        }, status=status.HTTP_201_CREATED)


class DailyTaskViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin,
                       viewsets.GenericViewSet):
    queryset = DailyTask.objects.all()
    serializer_class = serializers.DailyTaskSerializer
    parser_classes = (MultiPartParser, JSONParser)

    def get_serializer_class(self):
        if self.action in ['list', 'retrieve']:
            return serializers.DailyTaskDetailSerializer
        return serializers.DailyTaskSerializer

    def get_queryset(self):
        user = self.request.user
        if not (user and user.is_authenticated and hasattr(user, 'farmer')):
            return DailyTask.objects.none()

        queryset = DailyTask.objects.filter(crop_season__field__farmer=user.farmer)
        status_param = self.request.query_params.get('status')
        search_param = self.request.query_params.get('search')
        crop_id_param = self.request.query_params.get('crop_season_id')
        if status_param:
            queryset = queryset.filter(status=status_param)
        if crop_id_param:
            queryset = queryset.filter(crop_season_id=crop_id_param)
        if search_param:
            queryset = queryset.filter(
                Q(standard_process__title__icontains=search_param)
            )
        return queryset.order_by('id')

    def get_permissions(self):
        return [perms.IsTaskOwner()]

    def partial_update(self, request, *args, **kwargs):
        instance = self.get_object()
        serializer = self.get_serializer(instance, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)


class ProductViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.DestroyModelMixin,
                     viewsets.GenericViewSet):
    queryset = Product.objects.filter(active=True)
    serializer_class = serializers.ProductSerializer
    pagination_class = paginators.ProductPaginator
    parser_classes = (MultiPartParser, JSONParser)
    filter_backends = [DjangoFilterBackend, filters.OrderingFilter, filters.SearchFilter]
    filterset_fields = ['category']
    search_fields = ['name']
    ordering_fields = ['price']
    ordering = ['price']

    def get_permissions(self):
        if self.action == 'create':
            return [perms.IsVerifiedStore()]
        if self.action in ['update', 'partial_update', 'destroy', 'my_products']:
            return [perms.IsProductOwnerAndVerified()]
        return [permissions.IsAuthenticated()]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(store=request.user.store)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        is_partial = kwargs.pop('partial', False) or request.method == 'PATCH'
        serializer = self.get_serializer(instance, data=request.data, partial=is_partial)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(methods=['get'], detail=False, url_path='my-products')
    def my_products(self, request):
        queryset = Product.objects.select_related('store').filter(store=request.user.store,active = True)
        queryset = self.filter_queryset(queryset)
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    def perform_destroy(self, instance):
        instance.active = False
        instance.save()


class EventViewSet(mixins.ListModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    queryset = Event.objects.filter(active=True)
    serializer_class = serializers.EventSerializer
    parser_classes = (MultiPartParser, JSONParser)
    pagination_class = paginators.EventPaginator
    filter_backends = [DjangoFilterBackend,filters.SearchFilter]
    filterset_fields = ['province','commune']
    search_fields = ['title']

    def get_permissions(self):
        if self.action in ['destroy', 'my_events', 'update', 'partial_update','participants','export-excel','dashboard']:
            return [perms.IsEventOwnerAndVerified()]
        if self.action == 'create':
            return [perms.IsVerifiedCompany()]
        return [permissions.IsAuthenticated()]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save(company=request.user.company)
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        is_partial = kwargs.pop('partial', False) or request.method == 'PATCH'
        serializer = self.get_serializer(instance, data=request.data, partial=is_partial)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(methods=['get'], detail=False, url_path='my-events')
    def my_events(self, request):
        queryset = Event.objects.select_related('company').filter(company=request.user.company,active=True)
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = self.get_serializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = self.get_serializer(queryset, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['get'], url_path='participants')
    def participants(self, request, pk=None):
        event = self.get_object()
        registrations = EventRegistration.objects.filter(event=event).select_related('user')
        page = self.paginate_queryset(registrations)
        if page is not None:
            serializer = serializers.ParticipantSerializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        serializer = serializers.ParticipantSerializer(registrations, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)

    @action(detail=True, methods=['post'])
    def join(self, request, pk=None):
        event = self.get_object()
        user = request.user.farmer
        registration = EventRegistration.objects.filter(event=event, user=user).first()
        if registration:
            registration.delete()
            return Response({'message': 'Đã hủy tham gia sự kiện', 'is_joined': False}, status=status.HTTP_200_OK)
        else:
            current_count = event.registrations.count()
            if event.max_participants > 0 and current_count >= event.max_participants:
                return Response({'detail': 'Sự kiện đã hết chỗ đăng ký!'}, status=status.HTTP_400_BAD_REQUEST)
            EventRegistration.objects.create(event=event, user=user)
            return Response({'message': 'Đăng ký tham gia thành công!', 'is_joined': True}, status=status.HTTP_200_OK)

    @action(detail=True, methods=['get'], url_path='export-excel')
    def export_excel(self, request, pk=None):
        event = self.get_object()
        registrations = EventRegistration.objects.filter(event=event).select_related(
            'user', 'user__province', 'user__commune'
        )
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Danh sách tham gia sự kiện"
        headers = ['STT', 'Họ và tên', 'Xã', 'Tỉnh', 'Ngày đăng ký']
        ws.append(headers)
        for index, reg in enumerate(registrations, start=1):
            farmer = getattr(reg.user, 'farmer', None)
            name = "Khách"
            commune_name = "Chưa cập nhật"
            province_name = "Chưa cập nhật"
            if farmer:
                first = getattr(farmer, 'first_name', '').strip()
                last = getattr(farmer, 'last_name', '').strip()
                name = f"{first} {last}".strip() or "Khách"
                if getattr(farmer, 'commune', None):
                    commune_name = farmer.commune.name
                if getattr(farmer, 'province', None):
                    province_name = farmer.province.name
            created_at = getattr(reg, 'created_at', None)
            if created_at:
                if timezone.is_naive(created_at):
                    created_at = timezone.make_aware(created_at)
                local_dt = timezone.localtime(created_at)
                date_str = local_dt.strftime("%d/%m/%Y %H:%M")
            else:
                date_str = ""
            ws.append([index, name, commune_name, province_name, date_str])
        for col_cells in ws.columns:
            length = max(len(str(cell.value) or "") for cell in col_cells)
            ws.column_dimensions[get_column_letter(col_cells[0].column)].width = length + 2
        response = HttpResponse(
            content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
        response['Content-Disposition'] = f'attachment; filename=Danh_sach_nong_dan_EVT_{event.id}.xlsx'
        wb.save(response)
        return response

    @action(detail=False, methods=['get'], url_path='dashboard')
    def dashboard(self, request):
        company = request.user.company
        total_events = Event.objects.filter(company=company, active=True).count()
        total_participants = EventRegistration.objects.filter(event__company=company,event__active=True).count()
        top_event_obj = Event.objects.filter(company=company, active=True).annotate(participant_count=Count('registrations')).order_by('-participant_count').first()

        top_event = None
        if top_event_obj:
            serializer_data = serializers.EventSerializer(top_event_obj, context={'request': request}).data
            top_event = {
                'id': serializer_data.get('id'),
                'title': serializer_data.get('title'),
                'participant_count': top_event_obj.participant_count,
                'image': serializer_data.get('image'),
            }
        now = timezone.now()
        six_months_ago = now - timedelta(days=6 * 30)
        monthly_regs = EventRegistration.objects.filter(
            event__company=company,
            created_at__gte=six_months_ago
        ).annotate(
            month=TruncMonth('created_at')
        ).values('month').annotate(
            count=Count('id')
        ).order_by('month')
        chart_data = []
        monthly_dict = {item['month'].strftime('%m/%Y'): item['count'] for item in monthly_regs if item['month']}
        for i in range(5, -1, -1):
            target_month = now - timedelta(days=i * 30)
            month_key = target_month.strftime('%m/%Y')
            chart_data.append({
                'label': f"T{target_month.month}",
                'value': monthly_dict.get(month_key, 0)
            })

        return Response({
            'total_events': total_events,
            'total_participants': total_participants,
            'top_event': top_event,
            'chart_data': chart_data
        }, status=200)

    def perform_destroy(self, instance):
        instance.active = False
        instance.save()


class OrderViewSet(mixins.ListModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet, mixins.RetrieveModelMixin):
    queryset = Order.objects.filter(active=True)
    serializer_class = serializers.OrderSerializer
    parser_classes = (MultiPartParser, JSONParser)
    pagination_class = paginators.OrderPaginator
    filter_backends = (filters.SearchFilter,)
    search_fields = ('id','farmer__phone')

    def get_permissions(self):
        if self.action in ['create']:
            return [perms.IsFarmer()]
        if self.action == 'destroy':
            return [permissions.IsAdminUser()]
        if self.action == 'change_status':
            return [perms.IsProductOwnerAndVerified()]
        return [permissions.IsAuthenticated()]

    def get_queryset(self):
        user = self.request.user
        if not user.is_authenticated:
            return Order.objects.none()
        if hasattr(user, 'farmer'):
            queryset = Order.objects.filter(farmer=user.farmer, active=True)
        elif hasattr(user, 'store'):
            queryset = Order.objects.filter(store=user.store, active=True)
        else:
            return Order.objects.none()
        status_param = self.request.query_params.get('status', None)
        if status_param:
            queryset = queryset.filter(status=status_param)
        return queryset.order_by('-id')

    def create(self, request, *args, **kwargs):
        data = request.data
        store_id = data.get('store_id')
        crop_season_id = data.get('crop_season_id')
        payment_method = data.get('payment_method', 'cash')
        items = data.get('items', [])
        if not items:
            return Response({'error': 'Đơn hàng không có sản phẩm'}, status=status.HTTP_400_BAD_REQUEST)
        if not store_id:
            return Response({'error': 'Vui lòng cung cấp store_id'}, status=status.HTTP_400_BAD_REQUEST)
        order_status = 'waiting_payment' if payment_method == 'banking' else 'confirmed'
        cart_item_ids_to_delete = []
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
            expense_items_to_create = []
            for item in items:
                product = Product.objects.select_for_update().get(id=item['product_id'])
                qty = int(item['quantity'])
                if product.stock < qty:
                    raise ValidationError(f"Sản phẩm {product.name} chỉ còn {product.stock}.")
                product.stock -= qty
                product.save()
                item_total = product.price * qty
                total_amount += item_total
                OrderItem.objects.create(
                    order=order,
                    product=product,
                    quantity=qty,
                    price=product.price
                )
                expense_items_to_create.append({
                    'category_name': product.category.name,
                    'product_name': product.name,
                    'qty': qty,
                    'item_total': item_total
                })
                if 'cart_item_id' in item and item['cart_item_id']:
                    cart_item_ids_to_delete.append(item['cart_item_id'])

            order.total = total_amount
            order.save()
            if order_status == 'confirmed':
                if payment_method == 'debt':
                    debt_balance, _ = DebtBalance.objects.get_or_create(
                        farmer=request.user.farmer,
                        store_id=store_id,
                        defaults={'total_amount': 0}
                    )
                    debt_balance.total_amount += order.total
                    debt_balance.save()
                    DebtTransaction.objects.create(
                        debt_balance=debt_balance,
                        order=order,
                        transaction_type='INCREASE',
                        amount=order.total,
                        note=f"Mua nợ vật tư đơn hàng #{order.id}"
                    )
                if crop_season_id:
                    payment_status = "Mua nợ" if payment_method == 'debt' else "Đã thanh toán (Tiền mặt)"
                    for exp_item in expense_items_to_create:
                        expense_category = get_expense_category(exp_item['category_name'])
                        Expense.objects.create(
                            order=order,
                            crop_season_id=crop_season_id,
                            category=expense_category,
                            amount=exp_item['item_total'],
                            note=f"{payment_status}: {exp_item['qty']} x {exp_item['product_name']} (ĐH #{order.id})"
                        )

            if cart_item_ids_to_delete and hasattr(request.user, 'farmer'):
                CartItem.objects.filter(
                    id__in=cart_item_ids_to_delete,
                    cart__farmer=request.user.farmer
                ).delete()
            response_data = {
                "order_id": order.id,
                "total": total_amount,
                "status": order.status,
                "payment_method": payment_method
            }
            if payment_method == 'banking':
                response_data['qr_url'] = generate_vietqr_url(order)
            return Response(response_data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'], url_path='confirm-payment')
    def confirm_payment(self, request, pk=None):
        order = self.get_object()
        if order.status != 'waiting_payment':
            return Response({'error': 'Chỉ có thể xác nhận đơn hàng đang chờ thanh toán.'},
                            status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            order.status = 'confirmed'
            order.save()
            if order.crop_season_id:
                for item in order.orderitem_set.all():
                    expense_category = get_expense_category(item.product.category.name)
                    Expense.objects.create(
                        order=order,
                        crop_season_id=order.crop_season_id,
                        category=expense_category,
                        amount=item.price * item.quantity,
                        note=f"Đã thanh toán (Chuyển khoản): {item.quantity} x {item.product.name} (ĐH #{order.id})"
                    )
        return Response({'success': True, 'message': 'Đã xác nhận thanh toán thành công.'})

    @action(detail=True, methods=['post'], url_path='cancel')
    def cancel_order(self, request, pk=None):
        order = self.get_object()
        if order.status != 'waiting_payment':
            return Response({'error': 'Chỉ có thể hủy đơn hàng đang chờ thanh toán.'},
                            status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            order.status = 'cancelled'
            order.save()
            for item in order.orderitem_set.all():
                product = item.product
                product.stock += item.quantity
                product.save()
        return Response({'success': True, 'message': 'Đã hủy đơn hàng và hoàn kho thành công.'})

    @action(detail=True, methods=['post'], url_path='return')
    def return_order(self, request, pk=None):
        order = self.get_object()
        if order.status != 'confirmed':
            return Response({'error': 'Chỉ có thể trả lại hàng đối với đơn đã xác nhận.'},
                            status=status.HTTP_400_BAD_REQUEST)

        with transaction.atomic():
            order.status = 'returned'
            order.save()
            for item in order.orderitem_set.all():
                product = item.product
                product.stock += item.quantity
                product.save()
            Expense.objects.filter(order=order).delete()
            if order.payment_method == 'debt':
                debt_trans = DebtTransaction.objects.filter(order=order, transaction_type='INCREASE').first()
                if debt_trans:
                    debt_balance = debt_trans.debt_balance
                    debt_balance.total_amount -= order.total
                    debt_balance.save()
                    DebtTransaction.objects.create(
                        debt_balance=debt_balance,
                        order=order,
                        transaction_type='DECREASE',
                        amount=order.total,
                        note=f"Khách trả hàng - Giảm nợ ĐH #{order.id}"
                    )

        return Response({'success': True, 'message': 'Đã trả hàng, hoàn kho và cập nhật chi phí/công nợ thành công.'})


    @action(methods=['patch'], detail=True, url_path='change-status')
    def change_status(self, request, pk=None):
        order = self.get_object()
        serializer = serializers.OrderStatusUpdateSerializer(order, data=request.data, partial=True)
        if serializer.is_valid(raise_exception=True):
            serializer.save()
            return Response({"message": "Cập nhật thành công"}, status=status.HTTP_200_OK)

class CartItemViewSet(mixins.ListModelMixin, mixins.CreateModelMixin, mixins.UpdateModelMixin, mixins.DestroyModelMixin,
                      viewsets.GenericViewSet):
    serializer_class = serializers.CartItemSerializer
    parser_classes = (MultiPartParser, JSONParser)
    pagination_class = CartItemPaginator
    def get_permissions(self):
        return [perms.IsFarmer()]
    def get_queryset(self):
        user = self.request.user
        if hasattr(user, 'farmer'):
            return CartItem.objects.filter(cart__farmer=user.farmer).select_related('product', 'product__store')
        return CartItem.objects.none()
    def create(self, request, *args, **kwargs):
        user = request.user
        cart, _ = Cart.objects.get_or_create(farmer=user.farmer)
        product_id = request.data.get('product_id')
        try:
            quantity = int(request.data.get('quantity', 1))
        except ValueError:
            return Response({"error": "Số lượng không hợp lệ."}, status=status.HTTP_400_BAD_REQUEST)

        if not product_id:
            return Response({"error": "Vui lòng cung cấp product_id."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            product = Product.objects.get(id=product_id, active=True)
        except Product.DoesNotExist:
            return Response({"error": "Sản phẩm không tồn tại hoặc đã ngừng bán."}, status=status.HTTP_404_NOT_FOUND)
        if product.stock < quantity:
            return Response({"error": f"Sản phẩm {product.name} chỉ còn {product.stock} trong kho."},
                            status=status.HTTP_400_BAD_REQUEST)
        cart_item = CartItem.objects.filter(cart=cart, product=product).first()
        if cart_item:
            if product.stock < (cart_item.quantity + quantity):
                return Response({
                    "error": f"Trong giỏ đã có {cart_item.quantity}. Kho chỉ còn {product.stock}, không đủ để thêm {quantity}."
                }, status=status.HTTP_400_BAD_REQUEST)
            cart_item.quantity += quantity
            cart_item.save()
            serializer = self.get_serializer(cart_item)
            return Response(serializer.data, status=status.HTTP_200_OK)
        else:
            cart_item = CartItem.objects.create(cart=cart, product=product, quantity=quantity)
            serializer = self.get_serializer(cart_item)
            return Response(serializer.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        try:
            quantity = int(request.data.get('quantity', instance.quantity))
        except ValueError:
            return Response({"error": "Số lượng không hợp lệ."}, status=status.HTTP_400_BAD_REQUEST)
        if quantity <= 0:
            return Response({"error": "Số lượng phải lớn hơn 0."}, status=status.HTTP_400_BAD_REQUEST)
        if instance.product.stock < quantity:
            return Response({
                "error": f"Sản phẩm {instance.product.name} chỉ còn {instance.product.stock} trong kho."
            }, status=status.HTTP_400_BAD_REQUEST)
        instance.quantity = quantity
        instance.save()
        serializer = self.get_serializer(instance)
        return Response(serializer.data, status=status.HTTP_200_OK)
    @action(methods=['delete'], detail=False, url_path='clear')
    def clear_cart(self, request):
        user = request.user
        if hasattr(user, 'farmer'):
            deleted_count, _ = CartItem.objects.filter(cart__farmer=user.farmer).delete()
            return Response({
                "message": "Đã xóa toàn bộ sản phẩm khỏi giỏ hàng.",
                "deleted_count": deleted_count
            }, status=status.HTTP_200_OK)
        return Response({"error": "Hành động không hợp lệ."}, status=status.HTTP_403_FORBIDDEN)


class DebtBalanceViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = serializers.DebtBalanceSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        if hasattr(user, 'farmer'):
            return DebtBalance.objects.filter(farmer=user.farmer)
        elif hasattr(user, 'store'):
            return DebtBalance.objects.filter(store=user.store)
        return DebtBalance.objects.none()

    @action(detail=False, methods=['get'])
    def summary(self, request):
        queryset = self.get_queryset()
        total = queryset.aggregate(total_debt=Sum('total_amount'))['total_debt']
        return Response({'total_debt': total if total is not None else 0})

    @action(detail=True, methods=['get'])
    def transactions(self, request, pk=None):
        debt_balance = self.get_object()
        transactions = debt_balance.transactions.all().order_by('-created_at')
        serializer =serializers.DebtTransactionSerializer(transactions, many=True)
        return Response(serializer.data)

    @action(detail=True, methods=['post'], url_path='repayment')
    def repayment(self, request, pk=None):
        debt_balance = self.get_object()
        amount_data = request.data.get('amount')
        note = request.data.get('note', 'Nông dân thanh toán nợ')
        if not amount_data:
            return Response({'detail': 'Vui lòng nhập số tiền.'}, status=status.HTTP_400_BAD_REQUEST)
        try:
            amount = Decimal(str(amount_data))
            if amount <= 0:
                return Response({'detail': 'Số tiền phải lớn hơn 0.'}, status=status.HTTP_400_BAD_REQUEST)
        except ValueError:
            return Response({'detail': 'Số tiền không hợp lệ.'}, status=status.HTTP_400_BAD_REQUEST)
        with transaction.atomic():
            transaction_record = DebtTransaction.objects.create(
                debt_balance=debt_balance,
                amount=amount,
                transaction_type='DECREASE',
                note=note
            )
            debt_balance.total_amount -= amount
            debt_balance.save()

        return Response({'detail': 'Ghi nhận trả nợ thành công.'}, status=status.HTTP_201_CREATED)

class HarvestViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.DestroyModelMixin,
                     viewsets.GenericViewSet):
    serializer_class = serializers.HarvestSerializer
    parser_classes = (MultiPartParser, JSONParser)

    def get_queryset(self):
        user = self.request.user
        if user and user.is_authenticated and hasattr(user, 'farmer'):
            return Harvest.objects.filter(crop_season__field__farmer=user.farmer)
        return Harvest.objects.none()

    def get_permissions(self):
        if self.action in ['create', 'update', 'partial_update', 'destroy']:
            return [perms.IsCropOwner()]
        return [permissions.IsAuthenticated()]

    def create(self, request, *args, **kwargs):
        crop_season_id = request.data.get('crop_season')
        if Harvest.objects.filter(crop_season_id=crop_season_id).exists():
            return Response(
                {"error": 'Vụ mùa này đã được ghi nhận số liệu thu hoạch trước đó!'},
                status=status.HTTP_400_BAD_REQUEST
            )
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)

    def update(self, request, *args, **kwargs):
        instance = self.get_object()
        is_partial = kwargs.pop('partial', False) or request.method == 'PATCH'
        serializer = self.get_serializer(instance, data=request.data, partial=is_partial)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_200_OK)

    def perform_destroy(self, instance):
        instance.active = False
        instance.save()


class RiceVarietyViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = RiceVariety.objects.all()
    serializer_class = serializers.RiceVarietySerializer
    permission_classes = [permissions.IsAuthenticated]

class StandardProcessViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = StandardProcess.objects.all().order_by('day_age')
    serializer_class = serializers.StandardProcessSerializer
    filterset_fields = ['rice_variety']
    permission_classes = [permissions.IsAuthenticated]



class ProvinceViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Province.objects.all()
    serializer_class = serializers.ProvinceSerializer
    permission_classes = [permissions.AllowAny]


class CommuneViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Commune.objects.all()
    serializer_class = serializers.CommuneSerializer
    permission_classes = [permissions.AllowAny]
    def get_queryset(self):
        queryset = super().get_queryset()
        province_id = self.request.query_params.get('province_id')
        if province_id:
            queryset = queryset.filter(province_id=province_id)
        return queryset


class ExpenseViewSet(viewsets.ModelViewSet):
    queryset = Expense.objects.all()
    serializer_class = serializers.ExpenseSerializer
    parser_classes = (MultiPartParser, JSONParser)

    def get_permissions(self):
        return [perms.IsCropOwner()]

    def get_queryset(self):
        queryset = Expense.objects.all()
        season_id = self.request.query_params.get('crop_season')
        if season_id is not None:
            queryset = queryset.filter(crop_season_id=season_id)
        return queryset
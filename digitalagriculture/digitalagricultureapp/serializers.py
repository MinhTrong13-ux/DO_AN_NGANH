from datetime import timedelta, date
from decimal import Decimal
from django.db.models import Sum
from django.utils import timezone
from rest_framework import serializers
from .models import (User, Farmer, Company, Store, Province, Commune, RiceVariety, StandardProcess, Field, CropSeason,
                     DailyTask, Expense, Harvest, Category, Product, Order, OrderItem, Event, Notification, BankName,
                     CartItem, Cart, DebtTransaction, DebtBalance, EventRegistration
                     )


class ProvinceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Province
        fields = '__all__'

class CommuneSerializer(serializers.ModelSerializer):
    class Meta:
        model = Commune
        fields = '__all__'


class BaseUserSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()
    province__name = serializers.CharField(source='province.name', read_only=True, default='')
    commune__name = serializers.CharField(source='commune.name', read_only=True, default='')
    class Meta:
        model = User
        fields = ['id', 'phone','role', 'first_name', 'last_name', 'email', 'avatar',
                  'province', 'commune','province__name','commune__name', 'address_detail', 'password']
        extra_kwargs = {
            'password': {'write_only': True, 'required': False}
        }

    def get_role(self, obj):
        if hasattr(obj, 'farmer'):
            return 'farmer'
        elif hasattr(obj, 'company'):
            return 'company'
        elif hasattr(obj, 'store'):
            return 'store'
        elif obj.is_superuser or obj.is_staff:
            return 'admin'
        return 'user'

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.avatar and hasattr(instance.avatar, 'url'):
            data['avatar'] = instance.avatar.url
        return data

    def create(self, validated_data):
        password = validated_data.pop('password', None)
        if not password:
            raise serializers.ValidationError({"password": "Mật khẩu là bắt buộc khi đăng ký."})
        model_class = self.Meta.model
        user = model_class(**validated_data)
        user.set_password(password)
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop('password', None)
        user = super().update(instance, validated_data)
        if password:
            user.set_password(password)
            user.save()
        return user

class ChangePasswordSerializer(serializers.Serializer):
    old_password = serializers.CharField(required=True)
    new_password = serializers.CharField(required=True)

class FarmerSerializer(BaseUserSerializer):
    class Meta(BaseUserSerializer.Meta):
        model = Farmer
        fields = BaseUserSerializer.Meta.fields


class CompanySerializer(BaseUserSerializer):
    class Meta(BaseUserSerializer.Meta):
        model = Company
        fields = BaseUserSerializer.Meta.fields + ['tax_code', 'is_verified', 'description']
        read_only_fields = ['is_verified']


class StoreSerializer(BaseUserSerializer):
    class Meta(BaseUserSerializer.Meta):
        model = Store
        fields = BaseUserSerializer.Meta.fields + ['tax_code', 'is_verified', 'description','bank','bank_account_no','bank_account_name']
        read_only_fields = ['is_verified']


class RiceVarietySerializer(serializers.ModelSerializer):
    class Meta:
        model = RiceVariety
        fields = '__all__'


class StandardProcessSerializer(serializers.ModelSerializer):
    class Meta:
        model = StandardProcess
        fields = '__all__'


class FieldSerializer(serializers.ModelSerializer):
    farmer = FarmerSerializer(read_only=True)
    class Meta:
        model = Field
        fields = '__all__'
        read_only_fields = ['farmer','active','created_at', 'updated_at']
    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.image:
            data['image'] = instance.image.url
        return data

class HarvestSerializer(serializers.ModelSerializer):
    cost_breakdown = serializers.SerializerMethodField()
    class Meta:
        model = Harvest
        fields = '__all__'
        read_only_fields = ['created_at', 'updated_at','active','total_income', 'total_cost', 'profit','cost_breakdown']

    def _harvest_financials(self, validated_data, instance=None):
        crop_season = validated_data.get('crop_season', instance.crop_season if instance else None)
        yield_kg = validated_data.get('yield_kg', instance.yield_kg if instance else Decimal('0.00'))
        selling_price = validated_data.get('selling_price', instance.selling_price if instance else Decimal('0.00'))
        total_expense = Expense.objects.filter(crop_season=crop_season).aggregate(Sum('amount'))['amount__sum']
        total_cost = total_expense if total_expense is not None else Decimal('0.00')
        total_income = yield_kg * selling_price
        profit = total_income - total_cost

        validated_data['total_cost'] = total_cost
        validated_data['total_income'] = total_income
        validated_data['profit'] = profit
        return validated_data

    def create(self, validated_data):
        validated_data = self._harvest_financials(validated_data)
        harvest= super().create(validated_data)
        crop_season = harvest.crop_season
        crop_season.status = 'COMPLETED'
        crop_season.save()
        return harvest

    def update(self, instance, validated_data):
        validated_data = self._harvest_financials(validated_data, instance)
        return super().update(instance, validated_data)

    def get_cost_breakdown(self, obj):
        expenses = Expense.objects.filter(crop_season=obj.crop_season)
        aggregated_costs = expenses.values('category').annotate(total=Sum('amount'))
        breakdown = {item['category']: item['total'] for item in aggregated_costs}

        return {
            'fertilizer': breakdown.get('FERTILIZER', Decimal('0.00')),
            'pesticide': breakdown.get('PESTICIDE', Decimal('0.00')),
            'seed': breakdown.get('SEED', Decimal('0.00')),
            'salary': breakdown.get('SALARY', Decimal('0.00')),
            'drone': breakdown.get('DRONE', Decimal('0.00')),
            'other': breakdown.get('OTHER', Decimal('0.00')),
        }

class CropSeasonSerializer(serializers.ModelSerializer):
    harvest = HarvestSerializer(read_only=True)
    total_expenses = serializers.SerializerMethodField()
    name = serializers.CharField(read_only=True)
    field_id = serializers.IntegerField(source='field.id', read_only=True)
    class Meta:
        model = CropSeason
        fields = '__all__'
        read_only_fields = ['name','expected_harvest', 'created_at', 'updated_at']

    def get_total_expenses(self, obj):
        total = obj.expense_set.aggregate(total=Sum('amount'))['total']
        return float(total) if total is not None else 0.0

    def to_representation(self, instance):
        data = super().to_representation(instance)
        data['field_id'] = instance.field_id
        if instance.field:
            data['field'] = FieldSerializer(instance.field).data
        if instance.rice_variety:
            data['rice_variety'] = {
                'id': instance.rice_variety.id,
                'name': getattr(instance.rice_variety, 'name', '')
            }

        if hasattr(instance, 'dailytask_set'):
            tasks = instance.dailytask_set.all()
            data['tasks'] = DailyTaskDetailSerializer(tasks, many=True).data

        if hasattr(instance, 'harvest_set') and instance.harvest_set.exists():
            harvest = instance.harvest_set.first()
            data['harvest'] = HarvestSerializer(harvest).data
        return data

    def create(self, validated_data):
        field = validated_data.get('field')
        if field:
            has_unharvested = CropSeason.objects.filter(
                field=field,
                status__in=['PREPARE', 'ONGOING']
            ).exists()
            if has_unharvested:
                raise serializers.ValidationError(
                    {
                        "field": "Thửa ruộng này đang có mùa vụ chưa thu hoạch (đang chuẩn bị hoặc đang canh tác), không thể tạo mới."}
                )
        sowing_days = validated_data.get('sowing_days')
        rice_variety = validated_data.get('rice_variety')
        if sowing_days and rice_variety:
            validated_data['expected_harvest'] = sowing_days + timedelta(days=rice_variety.growth_days)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        sowing_days = validated_data.get('sowing_days', instance.sowing_days)
        rice_variety = validated_data.get('rice_variety', instance.rice_variety)
        if sowing_days and rice_variety:
            validated_data['expected_harvest'] = sowing_days + timedelta(days=rice_variety.growth_days)
        return super().update(instance, validated_data)

class DailyTaskDetailSerializer(serializers.ModelSerializer):
    standard_process_title =serializers.CharField(source='standard_process.title', read_only=True, default='')
    standard_process_description = serializers.CharField(source='standard_process.description', read_only=True, default='')
    field_name = serializers.CharField(source='crop_season.field.field_name', read_only=True, default='')
    area_name = serializers.CharField(source='crop_season.field.address_detail', read_only=True, default='')
    class Meta:
        model = DailyTask
        fields = ['id','crop_season','standard_process','standard_process_title','standard_process_description','field_name','area_name','work_date','actual_date',
            'status']

class DailyTaskSerializer(serializers.ModelSerializer):
    class Meta:
        model = DailyTask
        fields = '__all__'
        read_only_fields = ['work_date', 'actual_date']
    def _handle_task_(self, validated_data, instance=None):
        crop_season = validated_data.get('crop_season', instance.crop_season if instance else None)
        standard_process = validated_data.get('standard_process', instance.standard_process if instance else None)
        status = validated_data.get('status', instance.status if instance else 'PENDING')
        if crop_season and standard_process:
            validated_data['work_date'] = crop_season.sowing_days + timedelta(days=standard_process.day_age)
        if status == 'COMPLETED':
            if not (instance and instance.actual_date):
                validated_data['actual_date'] = timezone.now().date()
        else:
            validated_data['actual_date'] = None
        return validated_data

    def create(self, validated_data):
        validated_data = self._handle_task_(validated_data)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        validated_data = self._handle_task_(validated_data, instance)
        return super().update(instance, validated_data)


class ExpenseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Expense
        fields = '__all__'
        read_only_fields = ['created_at', 'updated_at']


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = '__all__'
        read_only_fields = ['created_at', 'updated_at']


class ProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = '__all__'
        read_only_fields = ['store','created_at', 'updated_at','active']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.image:
            data['image'] = instance.image.url
        return data


class OrderItemSerializer(serializers.ModelSerializer):
    product_name = serializers.ReadOnlyField(source='product.name')
    product_image = serializers.SerializerMethodField()
    class Meta:
        model = OrderItem
        fields = '__all__'

    def get_product_image(self, obj):
        if obj.product and obj.product.image:
            return obj.product.image.url
        return None


class OrderSerializer(serializers.ModelSerializer):
    customer_name = serializers.SerializerMethodField()
    customer_phone = serializers.ReadOnlyField(source='farmer.phone')
    items = OrderItemSerializer(many=True, read_only=True, source='orderitem_set')
    date = serializers.DateTimeField(source='created_at', format="%d/%m/%Y %H:%M")
    class Meta:
        model = Order
        fields = '__all__'
        read_only_fields = ['created_at', 'updated_at','customer_name','customer_phone','items']

    def get_customer_name(self, obj):
        farmer = getattr(obj.farmer, 'farmer', None)
        if not farmer:
            return "Khách"
        first_name = getattr(farmer, 'first_name', '').strip()
        last_name = getattr(farmer, 'last_name', '').strip()
        return f"{first_name} {last_name}".strip() or "Khách"

    def get_date(self, obj):
        if getattr(obj, 'created_at', None):
            local_time = timezone.localtime(obj.created_at)
            return local_time.strftime("%d/%m/%Y %H:%M")
        return ""


class OrderStatusUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Order
        fields = ['status']
    def validate_status(self, value):
        if self.instance.status == 'completed' and value != 'completed':
            raise serializers.ValidationError("Không thể thay đổi trạng thái khi đơn hàng đã hoàn thành.")
        if self.instance.status == 'cancelled' and value != 'cancelled':
            raise serializers.ValidationError("Đơn hàng đã hủy không thể khôi phục trạng thái.")
        return value


class EventSerializer(serializers.ModelSerializer):
    class Meta:
        model = Event
        fields = '__all__'
        read_only_fields = ['company','active','created_at', 'updated_at']
    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.image:
            data['image'] = instance.image.url
        data['company_name'] = instance.company.first_name if instance.company else ''
        data['province_name'] = instance.province.name if instance.province else ''
        data['commune_name'] = instance.commune.name if instance.commune else ''
        now = timezone.now()
        if now < instance.start_date:
            data['status'] = "SẮP DIỄN RA"
        elif instance.start_date <= now <= instance.end_date:
            data['status'] = "ĐANG DIỄN RA"
        else:
            data['status'] = "ĐÃ KẾT THÚC"

        request = self.context.get('request')
        if request and request.user.is_authenticated:
            data['is_joined'] = EventRegistration.objects.filter(event=instance, user=request.user).exists()
        else:
            data['is_joined'] = False

        count = instance.registrations.count()
        data['participants_count'] = count
        data['max_participants'] = instance.max_participants
        data['is_full'] = (instance.max_participants > 0) and (count >= instance.max_participants)
        return data


class ParticipantSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()
    location = serializers.SerializerMethodField()
    date = serializers.DateTimeField(source='created_at',format="%d/%m/%Y %H:%M")
    avatar = serializers.ImageField(source='user.farmer.avatar', read_only=True)
    initials = serializers.SerializerMethodField()
    class Meta:
        model = EventRegistration
        fields = ['id', 'name', 'location', 'date', 'avatar', 'initials']

    def get_name(self, obj):
        farmer = getattr(obj.user, 'farmer', None)
        if not farmer:
            return "Khách"

        first_name = getattr(farmer, 'first_name', '').strip()
        last_name = getattr(farmer, 'last_name', '').strip()
        return f"{first_name} {last_name}".strip() or "Khách"

    def get_location(self, obj):
        farmer = getattr(obj.user, 'farmer', None)
        if farmer and farmer.commune and farmer.province:
            return f"{farmer.commune.name}, {farmer.province.name}"
        return "Chưa cập nhật"

    def get_initials(self, obj):
        farmer = getattr(obj.user, 'farmer', None)
        if not farmer:
            return "NN"
        first_name = getattr(farmer, 'first_name', '').strip()
        last_name = getattr(farmer, 'last_name', '').strip()
        full_name = f"{first_name} {last_name}".strip()
        if not full_name:
            return "NN"
        parts = full_name.split()
        if len(parts) >= 2:
            return f"{parts[0][0]}{parts[-1][0]}".upper()
        return full_name[:2].upper()

    def get_date(self, obj):
        if getattr(obj, 'created_at', None):
            local_time = timezone.localtime(obj.created_at)
            return local_time.strftime("%d/%m/%Y %H:%M")
        return ""

class BankSerializer(serializers.ModelSerializer):
    class Meta:
        model = BankName
        fields = ['id', 'code', 'bank_name','created_at', 'updated_at','active']

class CartItemSerializer(serializers.ModelSerializer):
    product_name = serializers.ReadOnlyField(source='product.name')
    product_price = serializers.ReadOnlyField(source='product.price')
    product_image = serializers.SerializerMethodField()
    store_id = serializers.IntegerField(source='product.store.id', read_only=True)
    store_name = serializers.CharField(source='product.store.first_name', read_only=True)
    subtotal = serializers.SerializerMethodField()
    class Meta:
        model = CartItem
        fields = ['id', 'product', 'product_name', 'product_price', 'product_image', 'quantity', 'subtotal', 'store_id', 'store_name']
        read_only_fields = ['created_at', 'updated_at']
    def get_product_image(self, obj):
        if obj.product.image:
            return obj.product.image.url
        return None
    def get_subtotal(self, obj):
        return obj.product.price * obj.quantity

class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)
    total_price = serializers.SerializerMethodField()
    total_items = serializers.SerializerMethodField()
    class Meta:
        model = Cart
        fields = ['id', 'items', 'total_price', 'total_items']
    def get_total_price(self, obj):
        return sum(item.product.price * item.quantity for item in obj.items.all())
    def get_total_items(self, obj):
        return sum(item.quantity for item in obj.items.all())

class AddToCartSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    quantity = serializers.IntegerField(default=1, min_value=1)


class DebtTransactionSerializer(serializers.ModelSerializer):
    transaction_type_display = serializers.CharField(source='get_transaction_type_display', read_only=True)
    class Meta:
        model = DebtTransaction
        fields = ['id', 'transaction_type', 'transaction_type_display', 'amount', 'note', 'created_at']


class DebtBalanceSerializer(serializers.ModelSerializer):
    store_name = serializers.CharField(source='store.first_name', read_only=True)
    class Meta:
        model = DebtBalance
        fields = ['id', 'store_name', 'total_amount']

class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = '__all__'
        read_only_fields = ['created_at', 'updated_at','active']
from datetime import timedelta, date
from decimal import Decimal
from django.db.models import Sum
from django.utils import timezone
from rest_framework import serializers
from .models import (User, Farmer, Company, Store, Province, Commune, RiceVariety, StandardProcess, Field, CropSeason,
                     DailyTask, Expense, Harvest, Category, Product, Order, OrderItem, Event, BankName,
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
    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.bank:
            data['bank'] = instance.bank.bank_name
        return data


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

    def harvest_financials(self, validated_data, instance=None):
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
        validated_data = self.harvest_financials(validated_data)
        harvest= super().create(validated_data)
        crop_season = harvest.crop_season
        crop_season.status = 'COMPLETED'
        crop_season.save()
        return harvest

    def update(self, instance, validated_data):
        validated_data = self.harvest_financials(validated_data, instance)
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
    name = serializers.CharField(read_only=True)
    field_id = serializers.IntegerField(source='field.id', read_only=True)
    class Meta:
        model = CropSeason
        fields = '__all__'
        read_only_fields = ['name','expected_harvest', 'created_at', 'updated_at']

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
        if instance.sowing_days:
            month_year = instance.sowing_days.strftime("%m/%Y")
        else:
            month_year = "Chưa rõ"
        field_obj = getattr(instance, 'field', None)
        field_name = field_obj.field_name if field_obj else "Chưa có tên"
        data['name'] = f"Vụ {month_year} - {field_name}"

        if hasattr(instance, 'dailytask_set'):
            tasks = instance.dailytask_set.all()
            data['tasks'] = DailyTaskDetailSerializer(tasks, many=True).data

        if hasattr(instance, 'harvest_set') and instance.harvest_set.exists():
            harvest = instance.harvest_set.first()
            data['harvest'] = HarvestSerializer(harvest).data

        total = instance.expense_set.aggregate(total=Sum('amount', default=0))['total']
        data['total_expenses'] = float(total)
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
    def handle_task(self, validated_data, instance=None):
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
        validated_data = self.handle_task(validated_data)
        return super().create(validated_data)

    def update(self, instance, validated_data):
        validated_data = self.handle_task(validated_data, instance)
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
    class Meta:
        model = OrderItem
        fields = '__all__'
    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.product.image:
            data['image'] = instance.product.image.url
        return data


class OrderSerializer(serializers.ModelSerializer):
    customer_phone = serializers.ReadOnlyField(source='farmer.phone')
    items = OrderItemSerializer(many=True, read_only=True, source='orderitem_set')
    class Meta:
        model = Order
        fields = '__all__'
        read_only_fields = ['created_at', 'updated_at','customer_name','customer_phone','items']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        farmer = getattr(instance.farmer, 'farmer', None)
        if not farmer:
            return "Khách"
        first_name = getattr(farmer, 'first_name', '').strip()
        last_name = getattr(farmer, 'last_name', '').strip()
        full_name = f"{first_name} {last_name}".strip()
        data['customer_name'] = full_name

        created_at = getattr(instance, 'created_at', None)
        if created_at:
            if timezone.is_aware(created_at):
                created_at = timezone.localtime(created_at)
            data['date'] = created_at.strftime("%d/%m/%Y %H:%M")
        else:
            data['date'] = ""
        return data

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
    avatar = serializers.ImageField(source='user.farmer.avatar', read_only=True)
    class Meta:
        model = EventRegistration
        fields = ['id', 'avatar']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        user = getattr(instance, 'user', None)
        farmer = getattr(user, 'farmer', None) if user else None
        if farmer:
            first_name = getattr(farmer, 'first_name', '').strip()
            last_name = getattr(farmer, 'last_name', '').strip()
            full_name = f"{first_name} {last_name}".strip()
        else:
            full_name = ""
        data['name'] = full_name if full_name else "Khách"
        #Xử lý Địa điểm
        if farmer and getattr(farmer, 'commune', None) and getattr(farmer, 'province', None):
            data['location'] = f"{farmer.commune.name}, {farmer.province.name}"
        else:
            data['location'] = "Chưa cập nhật"
        created_at = getattr(instance, 'created_at', None)
        if created_at:
            if timezone.is_aware(created_at):
                created_at = timezone.localtime(created_at)
            data['date'] = created_at.strftime("%d/%m/%Y %H:%M")
        else:
            data['date'] = ""
        return data

class BankSerializer(serializers.ModelSerializer):
    class Meta:
        model = BankName
        fields = ['id', 'code', 'bank_name','created_at', 'updated_at','active']

class CartItemSerializer(serializers.ModelSerializer):
    product_name = serializers.ReadOnlyField(source='product.name')
    product_price = serializers.ReadOnlyField(source='product.price')
    store_id = serializers.IntegerField(source='product.store.id', read_only=True)
    store_name = serializers.CharField(source='product.store.first_name', read_only=True)
    class Meta:
        model = CartItem
        fields = ['id', 'product', 'product_name', 'product_price', 'quantity', 'store_id', 'store_name']
        read_only_fields = ['created_at', 'updated_at']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.product.image:
            data['image'] = instance.product.image.url
        data['subtotal'] = instance.product.price * instance.quantity
        return data

class CartSerializer(serializers.ModelSerializer):
    items = CartItemSerializer(many=True, read_only=True)
    class Meta:
        model = Cart
        fields = ['id', 'items']
    def to_representation(self, instance):
        data = super().to_representation(instance)
        total_price = 0
        for item in instance.items.all():
            total_price += item.product.price * item.quantity
        data['total_price'] = total_price
        total_items = 0
        for item in instance.items.all():
            total_items += item.quantity
        data['total_items'] = total_items
        return data

class AddToCartSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    quantity = serializers.IntegerField(default=1, min_value=1)


class DebtTransactionSerializer(serializers.ModelSerializer):
    transaction_type_display = serializers.CharField(source='get_transaction_type_display', read_only=True)
    class Meta:
        model = DebtTransaction
        fields = ['id', 'transaction_type', 'transaction_type_display', 'amount', 'note', 'created_at']


class DebtBalanceSerializer(serializers.ModelSerializer):
    class Meta:
        model = DebtBalance
        fields = ['id', 'total_amount']
    def to_representation(self, instance):
        data = super().to_representation(instance)
        store = getattr(instance, 'store', None)
        if store:
            first_name = getattr(store, 'first_name', '').strip()
            last_name = getattr(store, 'last_name', '').strip()
            full_name = f"{first_name} {last_name}".strip()
        else:
            full_name = ""
        data['store_name'] = full_name

        farmer = getattr(instance, 'farmer', None)
        if store:
            first_name = getattr(farmer, 'first_name', '').strip()
            last_name = getattr(farmer, 'last_name', '').strip()
            full_name_farmer = f"{first_name} {last_name}".strip()
        else:
            full_name_farmer = ""
        data['farmer_name'] = full_name_farmer
        return data


class StoreDashboardSerializer(serializers.Serializer):
    def to_representation(self, instance):
        request = self.context.get('request')
        best_selling_products = []
        for item in instance.get('best_selling_products', []):
            image_url = None
            raw_image = item.get('product__image')
            if raw_image:
                if isinstance(raw_image, str) and raw_image.startswith('http'):
                    image_url = raw_image
                else:
                    try:
                        dummy_product = Product(image=raw_image)
                        image_url = dummy_product.image.url
                    except Exception:
                        image_url = None

            best_selling_products.append({
                "name": item.get('product__name', ''),
                "category": item.get('product__category__name') or 'Chưa phân loại',
                "sold": item.get('sold', 0),
                "revenue": item.get('revenue', 0),
                "image": image_url
            })

        low_stock_alerts = [
            {"name": p.name, "left": p.stock}
            for p in instance.get('low_stock_alerts', [])
        ]
        return {
            "total_products": instance.get('total_products', 0),
            "total_revenue": float(instance.get('total_revenue', 0) or 0),
            "best_selling_products": best_selling_products,
            "low_stock_alerts": low_stock_alerts
        }


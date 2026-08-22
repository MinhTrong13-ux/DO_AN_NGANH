from django.contrib import admin
from django.db.models import Sum, Count
from rest_framework.utils import json

from .models import (
    User, Farmer, Company, Store, Province, Commune,
    RiceVariety, StandardProcess, Field, CropSeason,
    DailyTask, Expense, Harvest, Category, Product,
    Order, OrderItem, Event, Notification, BankName, Cart, CartItem, DebtBalance, DebtTransaction, EventRegistration
)
from unfold.admin import ModelAdmin, TabularInline
from unfold.sites import UnfoldAdminSite
from unfold.decorators import display

class DigitalAgricultureAdminSite(UnfoldAdminSite):
    site_header = 'HỆ THỐNG QUẢN LÝ NÔNG NGHIỆP SỐ'
    site_title = 'Hệ thống Quản lý Nông nghiệp Số'
    index_title = 'Trang quản trị hệ thống'
    index_template = 'admin/dashboard_index.html'

    def index(self, request, extra_context=None):
        total_farmers = Farmer.objects.count()
        total_stores = Store.objects.count()
        total_companies = Company.objects.count()
        total_revenue = Order.objects.filter(
            status__in=['confirmed', 'completed']).aggregate(Sum('total'))['total__sum'] or 0

        orders_by_status = Order.objects.values('status').annotate(count=Count('id'))
        order_status_labels = [item['status'].upper() for item in orders_by_status]
        order_status_data = [item['count'] for item in orders_by_status]

        farmers_by_province = Farmer.objects.values('province__name').annotate(count=Count('id')).order_by('-count')[:5]
        province_labels = [item['province__name'] or 'Chưa rõ' for item in farmers_by_province]
        province_data = [item['count'] for item in farmers_by_province]

        products_by_category = Product.objects.values('category__name').annotate(count=Count('id'))
        category_labels = [item['category__name'] or 'Khác' for item in products_by_category]
        category_data = [item['count'] for item in products_by_category]

        extra_context = extra_context or {}
        extra_context.update({
            'total_farmers': total_farmers,
            'total_stores': total_stores,
            'total_companies': total_companies,
            'total_revenue': total_revenue,
            'order_status_labels': json.dumps(order_status_labels),
            'order_status_data': json.dumps(order_status_data),
            'province_labels': json.dumps(province_labels),
            'province_data': json.dumps(province_data),
            'category_labels': json.dumps(category_labels),
            'category_data': json.dumps(category_data),
        })
        return super().index(request, extra_context=extra_context)


admin_site = DigitalAgricultureAdminSite("myagriculture")


@admin.action(description='Duyệt tài khoản')
def verify_accounts(modeladmin, request, queryset):
    updated = queryset.update(is_verified=True)
    modeladmin.message_user(request, f"Đã duyệt thành công {updated} tài khoản.")


@admin.action(description='Hủy xác minh tài khoản')
def unverify_accounts(modeladmin, request, queryset):
    updated = queryset.update(is_verified=False)
    modeladmin.message_user(request, f"Đã hủy xác minh {updated} tài khoản.")


@admin.action(description='Duyệt hiển thị bài đăng sự kiện')
def approve_posts(modeladmin, request, queryset):
    updated = queryset.update(active=True)
    modeladmin.message_user(request, f"Đã duyệt hiển thị {updated} sự kiện.")


@admin.action(description='Ẩn bài đăng sự kiện (Khóa)')
def hide_posts(modeladmin, request, queryset):
    updated = queryset.update(active=False)
    modeladmin.message_user(request, f"Đã ẩn {updated} sự kiện.")

@admin.action(description='Hủy đơn hàng')
def order_cancel(modeladmin, request, queryset):
    updated = queryset.update(status = 'cancelled')
    modeladmin.message_user(request,f'Đã hủy {updated} đơn hàng')


class UserAdmin(ModelAdmin):
    list_display = ('phone', 'email', 'first_name', 'last_name', 'get_active_status', 'is_staff', 'get_user_type')
    search_fields = ('phone', 'email', 'first_name', 'last_name')
    list_filter = ('is_active', 'is_staff', 'is_superuser')
    def get_queryset(self, request):
        return super().get_queryset(request).select_related('farmer', 'company', 'store')
    @display(
        description='Loại tài khoản',
        label={
            'Nông dân': 'info',
            'Doanh nghiệp': 'warning',
            'Cửa hàng': 'success',
            'Quản trị viên (Admin)': 'danger',
            'Chưa phân loại': 'secondary',
        }
    )
    def get_user_type(self, obj):
        if hasattr(obj, 'farmer') and obj.farmer is not None:
            return 'Nông dân'
        if hasattr(obj, 'company') and obj.company is not None:
            return 'Doanh nghiệp'
        if hasattr(obj, 'store') and obj.store is not None:
            return 'Cửa hàng'
        if obj.is_superuser:
            return 'Quản trị viên (Admin)'
        return 'Chưa phân loại'

    @display(description='Trạng thái', label={True: 'success', False: 'danger'})
    def get_active_status(self, obj):
        return obj.is_active


class BankAdmin(ModelAdmin):
    list_display = ('code', 'bank_name', 'active')
    search_fields = ('code', 'bank_name')
    list_filter = ('active',)


class ExpenseAdmin(ModelAdmin):
    list_display = ('amount', 'category', 'crop_season')
    list_filter = ('category', 'crop_season')

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('crop_season')


class FarmerAdmin(ModelAdmin):
    list_display = ('phone', 'email', 'first_name', 'last_name', 'province', 'commune', 'get_active_status')
    search_fields = ('phone', 'email', 'first_name', 'last_name')
    list_filter = ('province', 'is_active')

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('province', 'commune')

    @display(description='Trạng thái', label={True: 'success', False: 'danger'})
    def get_active_status(self, obj):
        return obj.is_active


class CompanyAdmin(ModelAdmin):
    list_display = ('phone', 'email', 'tax_code', 'get_verified_status', 'get_active_status')
    search_fields = ('phone', 'email', 'tax_code')
    list_filter = ('is_verified', 'is_active', 'province')
    actions = [verify_accounts, unverify_accounts]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('province')

    @display(description='Xác minh', label={True: 'success', False: 'warning'})
    def get_verified_status(self, obj):
        return obj.is_verified

    @display(description='Trạng thái', label={True: 'success', False: 'danger'})
    def get_active_status(self, obj):
        return obj.is_active


class StoreAdmin(ModelAdmin):
    list_display = ('phone', 'email', 'tax_code', 'get_verified_status', 'get_active_status')
    search_fields = ('phone', 'email', 'tax_code')
    list_filter = ('is_verified', 'is_active', 'province')
    actions = [verify_accounts, unverify_accounts]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('province')

    @display(description='Xác minh', label={True: 'success', False: 'warning'})
    def get_verified_status(self, obj):
        return obj.is_verified

    @display(description='Trạng thái', label={True: 'success', False: 'danger'})
    def get_active_status(self, obj):
        return obj.is_active


class ProvinceAdmin(ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)


class CommuneAdmin(ModelAdmin):
    list_display = ('name', 'province')
    search_fields = ('name', 'province__name')
    list_filter = ('province',)

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('province')


class CategoryAdmin(ModelAdmin):
    list_display = ('name', 'active', 'created_at')
    search_fields = ('name',)


class RiceVarietyAdmin(ModelAdmin):
    list_display = ('name', 'growth_days')
    search_fields = ('name',)


class StandardProcessAdmin(ModelAdmin):
    list_display = ('rice_variety', 'title', 'day_age')
    search_fields = ('title', 'rice_variety__name')
    list_filter = ('rice_variety',)

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('rice_variety')


class FieldAdmin(ModelAdmin):
    list_display = ('field_name', 'farmer', 'area', 'unit', 'province')
    search_fields = ('field_name', 'farmer__phone', 'farmer__first_name')
    list_filter = ('unit', 'province')

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('farmer', 'province')


class CropSeasonAdmin(ModelAdmin):
    list_display = ('name', 'rice_variety', 'sowing_days', 'expected_harvest', 'status', 'active')
    search_fields = ('name', 'field__field_name', 'rice_variety__name')
    list_filter = ('status', 'rice_variety')

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('field', 'rice_variety')


class ProductAdmin(ModelAdmin):
    list_display = ('name', 'store', 'category', 'price', 'stock', 'active')
    search_fields = ('name', 'store__phone')
    list_filter = ('category', 'active')

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('store', 'category')


class OrderItemInline(TabularInline):
    model = OrderItem
    extra = 0
    raw_id_fields = ('product',)


class OrderAdmin(ModelAdmin):
    list_display = ('id', 'farmer', 'store', 'total', 'status', 'created_at')
    search_fields = ('id', 'farmer__phone', 'store__phone')
    list_filter = ('status', 'created_at')
    inlines = [OrderItemInline]
    actions = [order_cancel]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('farmer', 'store')


class EventAdmin(ModelAdmin):
    list_display = ('title', 'company', 'province', 'commune', 'start_date', 'end_date', 'get_active_status')
    search_fields = ('title', 'company__phone', 'province__name')
    list_filter = ('active', 'province', 'start_date')
    actions = [approve_posts, hide_posts]

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('company', 'province', 'commune')

    @display(description='Trạng thái', label={True: 'success', False: 'warning'})
    def get_active_status(self, obj):
        return obj.active


class NotificationAdmin(ModelAdmin):
    list_display = ('user', 'title', 'is_read', 'created_at')
    search_fields = ('user__phone', 'title')
    list_filter = ('is_read',)

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('user')


class DailyTaskAdmin(ModelAdmin):
    list_display = ('get_field_name', 'standard_process', 'work_date', 'status')
    search_fields = ('crop_season__field__field_name', 'status')
    list_filter = ('status', 'crop_season__field__field_name')

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('crop_season__field', 'standard_process')

    @admin.display(description='Tên ruộng')
    def get_field_name(self, obj):
        return obj.crop_season.field.field_name if obj.crop_season and obj.crop_season.field else "-"


class HarvestAdmin(ModelAdmin):
    list_display = ('id', 'crop_season')
    def get_queryset(self, request):
        return super().get_queryset(request).select_related('crop_season')


class CartItemInline(TabularInline):
    model = CartItem
    extra = 0


class CartAdmin(ModelAdmin):
    list_display = ('id',)
    inlines = [CartItemInline]


class DebtBalanceAdmin(ModelAdmin):
    list_display = ('id', 'farmer', 'store')
    search_fields = ('farmer__phone', 'store__phone')

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('farmer', 'store')

admin_site.register(User, UserAdmin)
admin_site.register(Farmer, FarmerAdmin)
admin_site.register(Company, CompanyAdmin)
admin_site.register(Store, StoreAdmin)
admin_site.register(Province, ProvinceAdmin)
admin_site.register(Commune, CommuneAdmin)
admin_site.register(Category, CategoryAdmin)
admin_site.register(RiceVariety, RiceVarietyAdmin)
admin_site.register(StandardProcess, StandardProcessAdmin)
admin_site.register(Field, FieldAdmin)
admin_site.register(CropSeason, CropSeasonAdmin)
admin_site.register(Product, ProductAdmin)
admin_site.register(Order, OrderAdmin)
admin_site.register(Event, EventAdmin)
admin_site.register(Notification, NotificationAdmin)
admin_site.register(DailyTask, DailyTaskAdmin)
admin_site.register(Expense, ExpenseAdmin)
admin_site.register(Harvest, HarvestAdmin)
admin_site.register(BankName, BankAdmin)
admin_site.register(Cart, CartAdmin)
admin_site.register(CartItem)
admin_site.register(DebtBalance, DebtBalanceAdmin)
admin_site.register(DebtTransaction)
admin_site.register(EventRegistration)
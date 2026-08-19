from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin
from django.contrib.auth.models import Group
from django.db.models import Sum, Count
from rest_framework.utils import json

from .models import (
    User, Farmer, Company, Store, Province, Commune,
    RiceVariety, StandardProcess, Field, CropSeason,
    DailyTask, Expense, Harvest, Category, Product,
    Order, OrderItem, Event, Notification, BankName, Cart, CartItem, DebtBalance, DebtTransaction
)

class DigitalAgricultureAdminSite(admin.AdminSite):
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
        extra_context = extra_context or {}
        extra_context.update({
            'total_farmers': total_farmers,
            'total_stores': total_stores,
            'total_companies': total_companies,
            'total_revenue': total_revenue,
            'order_status_labels': json.dumps(order_status_labels),
            'order_status_data': json.dumps(order_status_data),
        })
        return super().index(request, extra_context=extra_context)
admin_site = DigitalAgricultureAdminSite("myagriculture")


@admin.action(description='Duyệt tài khoản ')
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


class UserAdmin(admin.ModelAdmin):
    list_display = ('phone', 'email', 'first_name', 'last_name', 'is_active', 'is_staff', 'is_superuser',
                    'get_user_type')
    search_fields = ('phone', 'email', 'first_name', 'last_name', 'get_user_type')
    list_filter = ('is_active', 'is_staff', 'is_superuser')

    def get_queryset(self, request):
        qs = super().get_queryset(request)
        return qs.select_related('farmer', 'company', 'store')

    @admin.display(description='Loại tài khoản')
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

class BankAdmin(admin.ModelAdmin):
    list_display = ('code','bank_name')
    search_fields = ('code', 'bank_name')
    list_filter = ('active',)

class ExpenseAdmin(admin.ModelAdmin):
    list_display = ('amount','category','crop_season__id')
    list_filter = ('category','crop_season__id')

class FarmerAdmin(admin.ModelAdmin):
    list_display = ('phone', 'email', 'first_name', 'last_name', 'province', 'commune', 'is_active')
    search_fields = ('phone', 'email', 'first_name', 'last_name')
    list_filter = ('province', 'is_active')


class CompanyAdmin(admin.ModelAdmin):
    list_display = ('phone', 'email', 'tax_code', 'is_verified', 'is_active')
    search_fields = ('phone', 'email', 'tax_code')
    list_filter = ('is_verified', 'is_active', 'province')
    actions = [verify_accounts, unverify_accounts]


class StoreAdmin(admin.ModelAdmin):
    list_display = ('phone', 'email', 'tax_code', 'is_verified', 'is_active')
    search_fields = ('phone', 'email', 'tax_code')
    list_filter = ('is_verified', 'is_active', 'province')
    actions = [verify_accounts, unverify_accounts]


class ProvinceAdmin(admin.ModelAdmin):
    list_display = ('name',)
    search_fields = ('name',)


class CommuneAdmin(admin.ModelAdmin):
    list_display = ('name', 'province')
    search_fields = ('name', 'province__name')
    list_filter = ('province',)


class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'active', 'created_at')
    search_fields = ('name',)


class RiceVarietyAdmin(admin.ModelAdmin):
    list_display = ('name', 'growth_days')
    search_fields = ('name',)


class StandardProcessAdmin(admin.ModelAdmin):
    list_display = ('rice_variety', 'title', 'day_age')
    search_fields = ('title', 'rice_variety__name')
    list_filter = ('rice_variety',)


class FieldAdmin(admin.ModelAdmin):
    list_display = ('field_name', 'farmer', 'area', 'unit', 'province')
    search_fields = ('field_name', 'farmer__phone', 'farmer__first_name')
    list_filter = ('unit', 'province')


class CropSeasonAdmin(admin.ModelAdmin):
    list_display = ('name', 'rice_variety', 'sowing_days', 'expected_harvest', 'status','active')
    search_fields = ('field__field_name', 'rice_variety__name')
    list_filter = ('status', 'rice_variety')


class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'store', 'category', 'price', 'stock', 'active')
    search_fields = ('name', 'store__phone')
    list_filter = ('category', 'active')


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    raw_id_fields = ('product',)


class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'farmer', 'store', 'total', 'status', 'created_at')
    search_fields = ('id', 'farmer__phone', 'store__phone')
    list_filter = ('status', 'created_at')
    inlines = [OrderItemInline]


class EventAdmin(admin.ModelAdmin):
    list_display = ('title', 'company', 'province', 'commune', 'start_date', 'end_date', 'active')
    search_fields = ('title', 'company__phone', 'province__name')
    list_filter = ('active', 'province', 'start_date')
    actions = [approve_posts, hide_posts]


class NotificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'title', 'is_read', 'created_at')
    search_fields = ('user__phone', 'title')
    list_filter = ('is_read',)


class DailyTaskAdmin(admin.ModelAdmin):
    list_display = ('crop_season__field__field_name', 'standard_process__title', 'work_date', 'status')
    search_fields = ('crop_season__field__field_name', 'status')
    list_filter = ('status', 'crop_season__field__field_name')


admin_site.register(Group, GroupAdmin)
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
admin_site.register(Expense,ExpenseAdmin)
admin_site.register(Harvest)
admin_site.register(BankName,BankAdmin)
admin_site.register(Cart)
admin_site.register(CartItem)
admin_site.register(DebtBalance)
admin_site.register(DebtTransaction)
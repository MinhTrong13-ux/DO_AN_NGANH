from cloudinary.models import CloudinaryField
from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.models import AbstractUser
from django.db import models
from decimal import Decimal


# Create your models here.

class CustomUserManager(BaseUserManager):
    def create_user(self, phone, password=None, **extra_fields):
        if not phone:
            raise ValueError('Số điện thoại là bắt buộc')
        extra_fields.setdefault('is_staff', False)
        extra_fields.setdefault('is_superuser', False)
        user = self.model(phone=phone, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, phone, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        if extra_fields.get('is_staff') is not True:
            raise ValueError('Superuser phải có is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('Superuser phải có is_superuser=True.')
        return self.create_user(phone, password, **extra_fields)


class Province(models.Model):
    name = models.CharField(max_length=100)
    def __str__(self):
        return self.name


class Commune(models.Model):
    province = models.ForeignKey(Province, on_delete=models.CASCADE)
    name = models.CharField(max_length=100)
    def __str__(self):
        return self.name


class User(AbstractUser):
    username = None
    phone = models.CharField(max_length=11, unique=True)
    province = models.ForeignKey(Province, on_delete=models.SET_NULL, null=True)
    commune = models.ForeignKey(Commune, on_delete=models.SET_NULL, null=True)
    address_detail = models.TextField(blank=True)
    avatar = CloudinaryField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    USERNAME_FIELD = 'phone'
    REQUIRED_FIELDS = []
    objects = CustomUserManager()


class Farmer(User):
    class Meta:
        verbose_name = 'Nông dân'
        verbose_name_plural = 'Nông dân'


class Company(User):
    tax_code = models.CharField(max_length=50,unique=True,null=True,blank=True)
    is_verified = models.BooleanField(default=False)
    description = models.TextField(blank=True)
    class Meta:
        verbose_name = 'Doanh nghiệp'
        verbose_name_plural = 'Doanh nghiệp'



class Store(User):
    tax_code = models.CharField(max_length=50, unique=True, null=True, blank=True)
    is_verified = models.BooleanField(default=False)
    description = models.TextField(blank=True)
    bank_id = models.CharField(max_length=20, null=True, blank=True, help_text="Mã ngân hàng (VD: MB, VCB, TCB)")
    bank_account_no = models.CharField(max_length=50, null=True, blank=True, help_text="Số tài khoản")
    bank_account_name = models.CharField(max_length=255, null=True, blank=True, help_text="Tên chủ tài khoản (Viết hoa không dấu)")
    class Meta:
        verbose_name = 'Cửa hàng'
        verbose_name_plural = 'Cửa hàng'



class BaseModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    active = models.BooleanField(default=True)

    class Meta:
        abstract = True


class RiceVariety(models.Model):
    name = models.CharField(max_length=100)
    growth_days = models.IntegerField()
    description = models.TextField(blank=True)
    def __str__(self):
        return self.name


class StandardProcess(models.Model):
    rice_variety = models.ForeignKey(RiceVariety, on_delete=models.CASCADE)
    day_age = models.IntegerField()
    title = models.CharField(max_length=100)
    description = models.TextField(blank=True)
    def __str__(self):
        return self.title


class Field(BaseModel):
    UNIT_CHOICES = (
        ('BIG', 'Công tầm lớn'),
        ('SMALL', 'Công tầm nhỏ'),
        ('HECTA', 'Hecta'),
    )
    farmer = models.ForeignKey(Farmer, on_delete=models.CASCADE)
    field_name = models.CharField(max_length=100)
    area = models.FloatField()
    unit = models.CharField(max_length=10, choices=UNIT_CHOICES, default='SMALL')
    image = CloudinaryField(null=True, blank=True)
    province = models.ForeignKey(Province, on_delete=models.SET_NULL, null=True)
    commune = models.ForeignKey(Commune, on_delete=models.SET_NULL, null=True)
    address_detail = models.TextField()


class CropSeason(BaseModel):
    STATUS_CHOICES = (
        ('PREPARE','Chuẩn bị trước canh tác'),
        ('ONGOING', 'Đang canh tác'),
        ('COMPLETED', 'Đã thu hoạch'),
    )
    field = models.ForeignKey(Field, on_delete=models.CASCADE, related_name='crop_seasons')
    rice_variety = models.ForeignKey(RiceVariety, on_delete=models.CASCADE)
    sowing_days = models.DateField()
    expected_harvest = models.DateField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES,default='PREPARE')


class DailyTask(models.Model):
    STATUS_CHOICES = (
        ('PENDING', 'Đang làm'),
        ('COMPLETED', 'Hoàn thành')
    )
    crop_season = models.ForeignKey(CropSeason, on_delete=models.CASCADE)
    standard_process = models.ForeignKey(StandardProcess, on_delete=models.CASCADE)
    work_date = models.DateField(editable=False, null=True, blank=True)
    actual_date = models.DateField(editable=False, null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='PENDING')

    def __str__(self):
        return self.standard_process.title

class Expense(BaseModel):
    CATEGORY_CHOICES = (
        ('FERTILIZER', 'Phân bón'),
        ('PESTICIDE', 'Thuốc trừ sâu'),
        ('SEED', 'Lúa giống'),
        ('SALARY', 'Tiền mướn nhân công'),
        ('DRONE', 'Thuê máy bay'),
        ('OTHER', 'Chi phí khác')
    )
    crop_season = models.ForeignKey(CropSeason, on_delete=models.CASCADE)
    task = models.ForeignKey(DailyTask, on_delete=models.SET_NULL, null=True)
    category = models.CharField(max_length=10, choices=CATEGORY_CHOICES)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    note = models.TextField(blank=True)


class Harvest(BaseModel):
    crop_season = models.OneToOneField(CropSeason, on_delete=models.CASCADE, related_name="harvest")
    yield_kg = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
    selling_price = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal('0.00'))
    total_income = models.DecimalField(max_digits=15, decimal_places=2, default=Decimal('0.00'), editable=False)
    total_cost = models.DecimalField(max_digits=15, decimal_places=2, default=Decimal('0.00'), editable=False)
    profit = models.DecimalField(max_digits=15, decimal_places=2, default=Decimal('0.00'), editable=False)


class Category(BaseModel):
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True)

    def __str__(self):
        return self.name


class Product(BaseModel):
    store = models.ForeignKey(Store, on_delete=models.CASCADE)
    name = models.CharField(max_length=255)
    category = models.ForeignKey(Category, on_delete=models.PROTECT)
    image = CloudinaryField('image')
    price = models.DecimalField(max_digits=12, decimal_places=2)
    stock = models.IntegerField()

    def __str__(self):
        return self.name


class Order(BaseModel):
    STATUS = (
        ('pending', 'Đang tiếp nhận đơn'),
        ('waiting_payment', 'Chờ chuyển khoản'),
        ('confirmed', 'Đã xác nhận'),
        ('shipping', 'Đang giao hàng'),
        ('completed', 'Đã giao'),
        ('cancelled', 'Đã hủy đơn'),
    )
    PAYMENT_METHODS = (
        ('cash', 'Tiền mặt'),
        ('debt', 'Ghi nợ'),
        ('banking', 'Chuyển khoản'),
    )
    farmer = models.ForeignKey(Farmer, on_delete=models.CASCADE, related_name="farmer_order")
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name="store_order")
    crop_season = models.ForeignKey(CropSeason, on_delete=models.SET_NULL, null=True, blank=True)
    total = models.DecimalField(max_digits=15, decimal_places=2, default=0)
    status = models.CharField(max_length=20, choices=STATUS, default='pending')
    payment_method = models.CharField(max_length=20, choices=PAYMENT_METHODS, default='cash')
    payment_code = models.CharField(max_length=50, unique=True, null=True, blank=True)


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE)
    product = models.ForeignKey(Product, on_delete=models.CASCADE)
    quantity = models.IntegerField()
    price = models.DecimalField(max_digits=12, decimal_places=2)


class DebtBalance(BaseModel):
    farmer = models.ForeignKey(Farmer, on_delete=models.CASCADE, related_name='debt_balances')
    store = models.ForeignKey(Store, on_delete=models.CASCADE, related_name='debt_balances')
    total_amount = models.DecimalField(max_digits=15, decimal_places=2, default=0, help_text="Tổng tiền đang nợ")
    class Meta:
        unique_together = ('farmer', 'store')
    def __str__(self):
        return f"{self.farmer.first_name} nợ {self.store.first_name}: {self.total_amount}"


class DebtTransaction(BaseModel):
    TRANSACTION_TYPES = (
        ('INCREASE', 'Mua nợ'),
        ('DECREASE', 'Trả nợ'),
    )
    debt_balance = models.ForeignKey(DebtBalance, on_delete=models.CASCADE, related_name='transactions')
    order = models.ForeignKey(Order, on_delete=models.SET_NULL, null=True, blank=True)
    transaction_type = models.CharField(max_length=15, choices=TRANSACTION_TYPES)
    amount = models.DecimalField(max_digits=15, decimal_places=2)
    note = models.TextField(blank=True, help_text="Ghi chú:Trả nợ đợt 1 vụ Hè Thu")
    def __str__(self):
        return f"{self.get_transaction_type_display()} - {self.amount}"

class Event(BaseModel):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    title = models.CharField(max_length=255)
    content = models.TextField()
    province = models.ForeignKey(Province, on_delete=models.CASCADE)
    commune = models.ForeignKey(Commune, on_delete=models.CASCADE)
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()

    def __str__(self):
        return self.title



class Notification(BaseModel):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    title = models.CharField(max_length=255)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
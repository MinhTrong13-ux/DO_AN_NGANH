from cloudinary.models import CloudinaryField
from django.contrib.auth.models import AbstractUser
from django.db import models
from decimal import Decimal


# Create your models here.
class User(AbstractUser):
    ROLE_CHOICES = (
        ('FARMER','Nông dân'),
        ('COMPANY','Doanh nghiệp'),
        ('STORE','Cửa hàng')
    )
    phone = models.CharField(max_length=11, unique=True)
    name = models.CharField(max_length=100)
    address = models.TextField()
    role = models.CharField(max_length=11, choices=ROLE_CHOICES, default='FARMER')
    avatar = CloudinaryField(null = True, blank = True)
    is_verified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

class Farmer(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)

class Company(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    description = models.TextField(blank=True)

class Store(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE)
    latitude = models.FloatField()
    longitude = models.FloatField()

class Province(models.Model):
    name = models.CharField(max_length=100)

class Commune(models.Model):
    province = models.ForeignKey(Province,on_delete=models.CASCADE)
    name = models.CharField(max_length=100)

class RiceVariety(models.Model):
    name = models.CharField(max_length=100)
    growth_days = models.IntegerField()
    description = models.TextField(blank=True)

class StandardProcess(models.Model):
    rice_variety = models.ForeignKey(RiceVariety, on_delete=models.CASCADE)
    day_age = models.IntegerField()
    title = models.CharField(max_length=100)
    description = models.TextField(blank=True)

class Field(models.Model):
   UNIT_CHOICES = (
       ('BIG','Công tầm lớn'),
       ('SMALL','Công tầm nhỏ'),
       ('HECTA','Hecta'),
   )
   farmer = models.ForeignKey(Farmer, on_delete=models.CASCADE)
   field_name = models.CharField(max_length=100)
   area = models.FloatField()
   unit = models.CharField(max_length=10, choices=UNIT_CHOICES, default='SMALL')
   address = models.TextField()

class CropSeason(models.Model):
    STATUS_CHOICES = (
        ('ONGOING','Đang canh tác'),
        ('COMPLETED','Đã thu hoạch'),
    )
    field = models.ForeignKey(Field, on_delete=models.CASCADE, related_name='crop_seasons')
    rice_variety = models.ForeignKey(RiceVariety, on_delete=models.CASCADE)
    sowing_days = models.DateField()
    expected_harvest = models.DateField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)

class DailyTask(models.Model):
    STATUS_CHOICES = (
        ('PENDING','Đang làm'),
        ('COMPLETED','Hoàn thành')
    )
    crop_season = models.ForeignKey(CropSeason, on_delete=models.CASCADE)
    standard_process = models.ForeignKey(StandardProcess, on_delete=models.CASCADE)
    work_date = models.DateField()
    status = models.CharField(max_length=10, choices=STATUS_CHOICES)

class Expense(models.Model):
    CATEGORY_CHOICES = (
        ('FERTILIZER','Phân bón'),
        ('PESTICIDE','Thuốc trừ sâu'),
        ('SEED','Lúa giống'),
        ('SALARY','Tiền mướn nhân công'),
        ('DRONE','Thuê máy bay'),
        ('OTHER','Chi phí khác')
    )
    crop_season = models.ForeignKey(CropSeason, on_delete=models.CASCADE)
    task = models.ForeignKey(DailyTask, on_delete=models.SET_NULL, null=True)
    category = models.CharField(max_length=10, choices=CATEGORY_CHOICES)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

from django.db.models import Sum

class Harvest(models.Model):
    crop_season = models.OneToOneField(CropSeason,on_delete=models.CASCADE,related_name="harvest")
    yield_kg = models.DecimalField(max_digits=10,decimal_places=2,default=Decimal('0.00'))
    selling_price = models.DecimalField( max_digits=12,decimal_places=2,default=Decimal('0.00'))
    total_income = models.DecimalField(max_digits=15,decimal_places=2,default=Decimal('0.00'),editable=False)
    total_cost = models.DecimalField(max_digits=15,decimal_places=2,default=Decimal('0.00'),editable=False )
    profit = models.DecimalField(max_digits=15,decimal_places=2,default=Decimal('0.00'),editable=False)
    def save(self, *args, **kwargs):
        total_expense = Expense.objects.filter(crop_season=self.crop_season).aggregate(Sum('amount'))['amount__sum']
        self.total_cost = total_expense if total_expense is not None else Decimal('0.00')
        self.total_income = self.yield_kg * self.selling_price
        self.profit = self.total_income - self.total_cost
        super().save(*args, **kwargs)
    def __str__(self):
        return f"Thu hoạch {self.crop_season} | LN: {self.profit:,} VND"

class Product(models.Model):
    store = models.ForeignKey(Store,on_delete=models.CASCADE)
    name = models.CharField(max_length=255)
    category = models.CharField(max_length=100)
    image = CloudinaryField('image')
    price = models.DecimalField(max_digits=12, decimal_places=2)
    stock = models.IntegerField()

class Order(models.Model):

    STATUS = (
        ('pending', 'Đang tiếp nhận đơn'),
        ('confirmed', 'Đã xác nhận'),
        ('shipping', 'Đang giao hàng'),
        ('completed', 'Đã giao'),
        ('cancelled', 'Đã hủy đơn'),
    )

    farmer = models.ForeignKey(User,on_delete=models.CASCADE)
    store = models.ForeignKey(Store,on_delete=models.CASCADE)
    total = models.DecimalField(max_digits=15,decimal_places=2)
    status = models.CharField(max_length=20,choices=STATUS)
    created_at = models.DateTimeField(auto_now_add=True)

class OrderItem(models.Model):
    order = models.ForeignKey(Order,on_delete=models.CASCADE)
    product = models.ForeignKey(Product,on_delete=models.CASCADE)
    quantity = models.IntegerField()
    price = models.DecimalField(max_digits=12,decimal_places=2)

class Event(models.Model):
    company = models.ForeignKey(Company,on_delete=models.CASCADE)
    title = models.CharField(max_length=255)
    content = models.TextField()
    province = models.ForeignKey(Province,on_delete=models.CASCADE)
    commune = models.ForeignKey(Commune,on_delete=models.CASCADE)
    start_date = models.DateTimeField()
    end_date = models.DateTimeField()
    approved = models.BooleanField(default=False)

class Notification(models.Model):
    user = models.ForeignKey(User,on_delete=models.CASCADE)
    title = models.CharField(max_length=255)
    message = models.TextField()
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

class Approval(models.Model):
    user = models.ForeignKey(User,on_delete=models.CASCADE)
    approved_by = models.ForeignKey(User,related_name="approved_users",on_delete=models.SET_NULL,null=True)
    status = models.CharField(max_length=30)
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
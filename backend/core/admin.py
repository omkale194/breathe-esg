from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import Organisation, User, IngestionRun, EmissionRow, AuditLog, SiteLookup

admin.site.register(Organisation)
admin.site.register(IngestionRun)
admin.site.register(EmissionRow)
admin.site.register(AuditLog)
admin.site.register(SiteLookup)

@admin.register(User)
class UserAdmin(BaseUserAdmin):
    fieldsets = BaseUserAdmin.fieldsets + (
        ("Breathe ESG", {"fields": ("organisation", "role")}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ("Breathe ESG", {"fields": ("organisation", "role")}),
    )

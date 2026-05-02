from django.contrib import admin

from .models import CorpRoster, CorpRosterMember, CorporationTitle, InactivityMail

class RosterMemberAdmin(admin.ModelAdmin):
    list_display = ('id', 'corp_member','eve_char','joined_corp','rank','last_login')

class InactivityMailAdmin(admin.ModelAdmin):
    list_display = ('date', 'recipient', 'subject')

admin.site.register(CorpRoster)
admin.site.register(CorpRosterMember, RosterMemberAdmin)
admin.site.register(CorporationTitle)
admin.site.register(InactivityMail, InactivityMailAdmin)

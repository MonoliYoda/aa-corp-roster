from allianceauth.services.hooks import MenuItemHook, UrlHook
from django.utils.translation import gettext_lazy as _
from allianceauth import hooks
from . import urls


class CorpRosterStats(MenuItemHook):
    def __init__(self):
        MenuItemHook.__init__(
            self,
            _('Corporation Roster'),
            'fas fa-id-card fa-fw',
            'corproster:view',
            navactive=['corproster:']
        )

    def render(self, request):
        if request.user.has_perm('corproster.view_corp_corproster'):
            return MenuItemHook.render(self, request)
        return ''


@hooks.register('menu_item_hook')
def register_menu():
    return CorpRosterStats()


@hooks.register('url_hook')
def register_url():
    return UrlHook(urls, 'corproster', r'^corproster/')

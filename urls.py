from django.urls import path
from . import views

app_name = 'corproster'
urlpatterns = [
    path('', views.corproster_view, name='view'),
    path('add/', views.corproster_add, name='add'),
    path('<int:corp_id>/', views.corproster_view, name='view_corp'),
    path('<int:corp_id>/update/', views.corproster_update, name='update'),
    path('member/<int:corprostermember_id>/edit/', views.corproster_member_edit, name='corproster_member_edit'),
    path('member/<int:corprostermember_id>/sendmail/', views.send_inactivity_mail, name='corproster_send_mail'),
    # path('search/', views.corpstats_search, name='search'),
]

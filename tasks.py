from celery import shared_task
from .models import CorpRoster, CorpRosterMember
import logging

logger = logging.getLogger(__name__)

@shared_task
def update_corp_titles():
    pass

def update_user_groups():
    pass
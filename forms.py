from django.forms import ModelForm
from .models import CorpRosterMember


class CorpRosterMemberForm(ModelForm):
    class Meta:
        model = CorpRosterMember

        fields = [
            'rank',
            'notified',
            'circumstance',
            'notes'
        ]

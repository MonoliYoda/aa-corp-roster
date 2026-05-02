import json
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required, permission_required
from django.views.decorators.csrf import ensure_csrf_cookie
from django.core.exceptions import PermissionDenied
from esi.decorators import token_required
from allianceauth.eveonline.models import EveCharacter, EveCorporationInfo
from django.contrib import messages
from bravado.exception import HTTPError
from django.core.exceptions import ObjectDoesNotExist
from allianceauth.corputils.models import CorpStats
from django.http import HttpResponse
from .models import CorpRoster, CorpRosterMember, InactivityMail
from .forms import CorpRosterMemberForm


@login_required
@permission_required('corproster.view_corp_corproster')
@token_required(scopes=[
    'esi-corporations.read_corporation_membership.v1',
    'esi-corporations.track_members.v1',
    'esi-corporations.read_titles.v1',
    'esi-mail.read_mail.v1',
    'esi-mail.send_mail.v1',
    'esi-mail.organize_mail.v1',
]
)
def corproster_add(request, token):
    try:
        if EveCharacter.objects.filter(character_id=token.character_id).exists():
            corp_id = EveCharacter.objects.get(character_id=token.character_id).corporation_id
        else:
            corp_id = \
                token.get_esi_client().Character.get_characters_character_id(
                    character_id=token.character_id).result()['corporation_id']
        try:
            corp = EveCorporationInfo.objects.get(corporation_id=corp_id)
        except EveCorporationInfo.DoesNotExist:
            corp = EveCorporationInfo.objects.create_corporation(corp_id)

        if not CorpStats.objects.filter(corp=corp).exists():
            messages.error(request, 'First add corp in the corpstats menu!')
            return redirect('corputils:view')

        cs = CorpStats.objects.get(corp=corp)
        cr, _ = CorpRoster.objects.get_or_create(token=token, corp_stats=cs)
        #try:
        #    cr = CorpRoster.objects.get(corp_stats=cs)
        #except CorpRoster.DoesNotExist:
        #    cr = CorpStats.objects.create
        status = False
        try:
            cs.update()
            status = cr.update()
        except HTTPError as e:
            messages.error(request, str(e))
        assert cr.pk  # ensure update was successful
        if status:
            messages.success(request, 'Corp roster successfully added')
            return redirect('corproster:view_corp', corp_id=corp.corporation_id)
        else:
            messages.error(request, 'Could not add corp roster, please check notifications')
            return redirect('corproster:view')
    # except IntegrityError:
    #     messages.error(request, 'Selected corp already has a roster module.')
    except AssertionError:
        messages.error(request, 'Failed to gather corporation statistics with selected token.')
    return redirect('corproster:view')


@login_required
@permission_required('corproster.view_corp_corproster')
@ensure_csrf_cookie
def corproster_view(request, corp_id=None):
    corpstats = None
    # get requested model
    if corp_id:
        corp = get_object_or_404(EveCorporationInfo, corporation_id=corp_id)
        corpstats = get_object_or_404(CorpStats, corp=corp)

    # get available models
    available = CorpStats.objects.visible_to(request.user).order_by('corp__corporation_name').select_related('corp')

    # ensure we can see the requested model
    if corpstats and corpstats not in available:
        raise PermissionDenied('You do not have permission to view the selected corporation statistics module.')

    # get default model if none requested
    if not corp_id and available.count() == 1:
        corpstats = available[0]
    elif not corp_id and available.count() > 1 and request.user.profile.main_character:
        # get their main corp if available
        try:
            corpstats = available.get(corp__corporation_id=request.user.profile.main_character.corporation_id)
        except CorpStats.DoesNotExist:
            pass

    context = {
        'available': available,
        'members': [],
        'mains': []
    }

    if corpstats:
        try:
            corproster = corpstats.corproster
        except CorpRoster.DoesNotExist:
            corproster = None
        if corproster:
            for member in corproster.members.all():
                try:
                    if member.main_character: # Does it have a main?
                        if member.corp_member.character_id == member.main_character.character_id:
                            # This is a main
                            # Check if inactivity mail sent since the last time the person joined corp
                            # TODO 
                            mail = InactivityMail.objects.filter(recipient=member, date__gt=member.joined_corp).order_by('-date').first()
                            if mail:
                                member.notified = True
                                member.notified_date = mail.date
                            context['mains'].append({'main': member, 'alts': member.alts})

                except ObjectDoesNotExist:
                    pass
                except AttributeError:
                    pass

        if corproster:
            context['corproster'] = corproster
            context['corpstats'] = corpstats

    return render(request, 'corproster/corproster.html', context=context)


@login_required
@permission_required('corproster.view_corp_corproster')
def corproster_update(request, corp_id):
    corp = get_object_or_404(EveCorporationInfo, corporation_id=corp_id)
    corpstats = get_object_or_404(CorpStats, corp=corp)

    available = CorpStats.objects.visible_to(request.user).order_by('corp__corporation_name').select_related('corp')
    if corpstats not in available:
        raise PermissionDenied('You do not have permission to update the selected corporation statistics module.')

    status = False
    try:
        corproster = corpstats.corproster
    except CorpRoster.DoesNotExist:
        raise PermissionDenied('No corproster object for this corp')
    try:
        status = corproster.update()
    except HTTPError as e:
        messages.error(request, str(e))
    if status:
        messages.success(request, 'Corp roster successfully updated')
        return redirect('corproster:view_corp', corp_id=corp.corporation_id)
    else:
        messages.error(request, 'Failed to update corp roster, please check notifications')
        return redirect('corproster:view')


@login_required
@permission_required('corproster.view_corp_corproster')
def corproster_member_edit(request, corprostermember_id):
    member = get_object_or_404(CorpRosterMember, pk=corprostermember_id)

    available = CorpStats.objects.visible_to(request.user).order_by('corp__corporation_name').select_related('corp')
    if member.corp_roster.corp_stats not in available:
        raise PermissionDenied('You do not have the permission to edit this roster member!')

    if request.method == 'POST':
        form = CorpRosterMemberForm(request.POST, instance=member)
        if form.is_valid():
            member = form.save()
            messages.success(request, 'Member updated')
            return redirect('corproster:view_corp', corp_id=member.corp_roster.corp_stats.corp.corporation_id)
    else:
        form = CorpRosterMemberForm(instance=member)

    return render(request, 'corproster/memberform.html', {
        'form': form
    })

@login_required
@permission_required('corproster.view_corp_corproster')
def send_inactivity_mail(request, corprostermember_id):
    cr_member = get_object_or_404(CorpRosterMember, pk=corprostermember_id)

    if request.method == 'POST' and cr_member:
        c = cr_member.corp_roster.token.get_esi_client()
        data = json.loads(request.body.decode())
        data['recipients'] = [{'recipient_id': cr_member.corp_member.character_id, 'recipient_type': 'character'}]
        try:
            mail_id = c.Mail.post_characters_character_id_mail(character_id=cr_member.corp_roster.token.character_id, mail=data)
            InactivityMail.objects.create(
                id=mail_id.result(),
                recipient=cr_member,
                subject=data['subject'],
                body=data['body']
            )
            return HttpResponse('Mail success!', status=200)
        except Exception as e:
            print('Exception in sending mail:')
            print(f"Error: {e}")
            return HttpResponse(f"Error: {e}", status=500)








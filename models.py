from django.db import models, connection
from esi.models import Token
from allianceauth.corputils.models import CorpStats, CorpMember
from allianceauth.eveonline.models import EveCharacter
from allianceauth.authentication.models import UserProfile
from django.contrib.auth.models import Group, User
from esi.errors import TokenError
from allianceauth.notifications import notify
from bravado.exception import HTTPForbidden
from django.utils.timezone import make_aware
import logging
from datetime import datetime, timezone

logger = logging.getLogger(__name__)


class CorpRoster(models.Model):
    token = models.ForeignKey(Token, on_delete=models.SET_NULL, null=True, blank=True)
    corp_stats = models.OneToOneField(CorpStats, on_delete=models.PROTECT)
    last_update = models.DateTimeField(auto_now=True)

    class Meta:
        permissions = (
            ('view_corp_corproster', 'Can view corp roster stats'),
        )

        verbose_name = 'corp roster'
        verbose_name_plural = 'corp roster'

    def __str__(self):
        return f"{self.__class__.__name__} for {self.corp_stats.corp}"

    # [
    #     {
    #         "character_id": 2113962345,
    #         "location_id": 60008422,
    #         "logoff_date": "2023-08-14T06:20:42Z",
    #         "logon_date": "2023-08-14T06:20:17Z",
    #         "ship_type_id": 11134,
    #         "start_date": "2020-06-23T19:52:00Z"
    #     }
    # ]
    def update(self):
        try:
            # Get all member activity
            try:
                with connection.cursor() as cursor:
                    cursor.execute("""SELECT 
                                    TRIM(SUBSTRING_INDEX(SUBSTRING_INDEX(alliance_mumble.murmur_users.name, '<', 1), ']', - 1)) AS character_name,
                                    last_active AS last_active_mumble,
                                    pathfinder.character.lastLogin AS last_active_pathfinder, 
                                    pathfinder.character.id AS character_id
                                    FROM alliance_mumble.murmur_users
                                    INNER JOIN
                                    pathfinder.character ON CONVERT( TRIM(SUBSTRING_INDEX(SUBSTRING_INDEX(alliance_mumble.murmur_users.name, '<', 1), ']', - 1)) USING UTF8MB4) = CONVERT( pathfinder.character.name USING UTF8MB4)
                                    ORDER BY TRIM(SUBSTRING_INDEX(SUBSTRING_INDEX(alliance_mumble.murmur_users.name, '<', 1), ']', - 1))""")
                    columns = [col[0] for col in cursor.description]
                    result = [dict(zip(columns, row)) for row in cursor.fetchall()]
            except:
                result = []

            c = self.token.get_esi_client()
            assert c.Character.get_characters_character_id(character_id=self.token.character_id).result()[
                       'corporation_id'] == int(self.corp_stats.corp.corporation_id)

            member_stats = c.Corporation.get_corporations_corporation_id_membertracking(corporation_id=self.corp_stats.corp.corporation_id)

            # Move this to cron tasks! We don't need to be updating the LIST of corp titles every time, only titles assigned to each member
            # -----------
            corp_titles = c.Corporation.get_corporations_corporation_id_titles(corporation_id=self.corp_stats.corp.corporation_id).result()
            for title in corp_titles:
                try:
                    t = CorporationTitle.objects.get(title_id=title['title_id'])
                    t.title_name = title['name']
                except CorporationTitle.DoesNotExist:
                    t = CorporationTitle(title_id=title['title_id'], title_name=title['name'])
                t.save()
            # -----------

            member_titles = c.Corporation.get_corporations_corporation_id_members_titles(corporation_id=self.corp_stats.corp.corporation_id).result()

            for stat in member_stats.result():
                try:
                    cm = CorpMember.objects.get(corpstats=self.corp_stats, character_id=stat['character_id'])
                except CorpMember.DoesNotExist:
                    continue

                if cm.main_character != cm.character:
                    # its an alt, skip it
                    continue
                
                # Get or create a corp roster member
                try:
                    crm = CorpRosterMember.objects.get(corp_roster=self, corp_member=cm)
                except CorpRosterMember.DoesNotExist:
                    if cm.main_character:
                        crm = CorpRosterMember(corp_roster=self, corp_member=cm, eve_char=cm.main_character)
                        crm.save()

                # TODO: Move this to a cron task
                # Get alts
                if crm.corp_member.alts:
                    for char in crm.corp_member.alts:
                        if char.character_id != crm.eve_char.character_id:
                            if char.corporation_id == self.corp_stats.corp.corporation_id:
                                crm.alts.add(char)
                    # Check for and remove the main from list of alts
                    if crm.alts.all():
                        for char in crm.alts.all():
                            if char.character_id == crm.eve_char.character_id:
                                crm.alts.remove(char)

                # TODO: Split these into separate configurable tasks, move to cron tasks
                # Mumble and Pathfinder activity parsing
                member_activity = next((record for record in result if record['character_id'] == crm.corp_member.character_id), None)
                if member_activity:
                    crm.last_on_mumble = make_aware(member_activity['last_active_mumble'])
                    crm.last_on_pathfinder = make_aware(member_activity['last_active_pathfinder'])

                # TODO Move this to cron tasks!
                # -----------
                # Evaluate ranks and select the highest priority one
                char_titles = next(char for char in member_titles if char["character_id"] == crm.corp_member.character_id)['titles']
                title_list = []
                for t in char_titles:
                    title = CorporationTitle.objects.get(title_id=t)
                    title_list.append(title)

                # Proactively remove all autogrouped titles
                autogroup_titles = CorporationTitle.objects.filter(enable_autogroup=True).all()
                user_profile = UserProfile.objects.get(main_character=crm.corp_member.main_character)
                crm.rank = None
                # Generate a list of groups to remove
                groups_toremove = []
                for title in autogroup_titles:
                    for group in title.autogroup.all():
                        if group not in groups_toremove:
                            groups_toremove.append(group)
                # Remove all automatic groups
                for group in groups_toremove:
                    user_profile.user.groups.remove(group)

                if title_list and crm.corp_member.main_character:
                    member_rank = max(title_list, key=lambda x: x.priority if x.priority else 0)
                    if member_rank:
                        crm.rank = member_rank.__str__()
                        # autogroup_titles = CorporationTitle.objects.filter(enable_autogroup=True).all()
                        if member_rank.enable_autogroup and member_rank.autogroup:
                            # user_profile = UserProfile.objects.get(main_character=crm.corp_member.main_character)
                            # Generate a list of groups to remove
                            # groups_toremove = []
                            # for title in autogroup_titles:
                            #     for group in title.autogroup.all():
                            #         if group not in groups_toremove:
                            #             groups_toremove.append(group)
                            # Re-add the groups already included in this rank
                            # for group in member_rank.autogroup.all():
                            #     groups_toremove.remove(group)
                            # Remove groups contained in other autogroup ranks
                            # for group in groups_toremove:
                            #     user_profile.user.groups.remove(group)
                            # Add groups contained in this rank
                            for group in member_rank.autogroup.all():
                                user_profile.user.groups.add(group)
                            #user_profile.user.save()
                # -----------

                crm.joined_corp = stat['start_date']
                crm.last_login = stat['logon_date']
                crm.last_logout = stat['logoff_date']
                crm.last_location = stat['location_id']
                crm.save()

                #TODO: members who no longer in corp, somehow keep track, perhaps the null field in object?

            # update the timer
            self.save()
            return True

        except TokenError as e:
            logger.warning(f"{self} failed to update: {e}")
            if self.token.user:
                notify(
                    self.token.user, "%s failed to update with your ESI token." % self,
                    message="Your token has expired or is no longer valid. Please consult with an admin.",
                    level="error")
        except HTTPForbidden as e:
            logger.warning(f"{self} failed to update: {e}")
            if self.token.user:
                notify(self.token.user, "%s failed to update with your ESI token." % self, message=f"{e.status_code}: {e.message}", level="error")

        except AssertionError:
            logger.warning("%s token character no longer in corp." % self)
            if self.token.user:
                notify(
                    self.token.user, "%s cannot update with your ESI token." % self,
                    message="%s cannot update with your ESI token as you have left corp." % self, level="error")
        return False


class CorpRosterMember(models.Model):
    corp_roster = models.ForeignKey(CorpRoster, on_delete=models.CASCADE, related_name='members')
    corp_member = models.OneToOneField(CorpMember, on_delete=models.SET_NULL, null=True, blank=True)
    eve_char = models.ForeignKey(EveCharacter, on_delete=models.SET_NULL, null=True, blank=False)
    alts = models.ManyToManyField(EveCharacter, related_name='corproster_alts')

    joined_corp = models.DateTimeField(null=True, blank=True)
    last_login = models.DateTimeField(null=True, blank=True)
    last_logout = models.DateTimeField(null=True, blank=True)
    last_location = models.PositiveBigIntegerField(null=True, blank=True)
    last_on_pathfinder = models.DateTimeField(null=True, blank=True)
    last_on_mumble = models.DateTimeField(null=True, blank=True)

    rank = models.CharField(max_length=256, null=True, blank=True)
    notified = models.BooleanField(null=True, blank=True)
    circumstance = models.TextField(blank=True)
    notes = models.TextField(blank=True)

    #TODO:
    # make notes an object, that can be attached with a timestamp -> then set of notes is available

    @property
    def main_character(self):
        return self.corp_member.main_character

    @property
    def in_corp(self):
        return self.corp_member is not None

    @property
    def num_alts(self):
        return len(self.corp_member.alts) - 1

    @property
    def has_alts(self):
        return self.num_alts > 0

    def __str__(self):
        return self.eve_char.__str__()

    @property
    def time_offline(self):
        return str(datetime.now(timezone.utc) - self.last_login).split(',')[0]

    @property
    def time_in_corp(self):
        return str(datetime.now(timezone.utc) - self.joined_corp).split(',')[0]


class CorporationTitle(models.Model):
    title_id = models.PositiveIntegerField()
    title_name = models.CharField(max_length=256, null=True, blank=True)
    priority = models.PositiveIntegerField(null=True, blank=True)
    short_name = models.CharField(max_length=256, null=True, blank=True)
    enable_autogroup = models.BooleanField(default=False)
    autogroup = models.ManyToManyField(Group, blank=True)

    def __str__(self):
        if not self.short_name:
            return self.title_name 
        return self.short_name


class InactivityMail(models.Model):
    id = models.PositiveIntegerField(primary_key=True)
    recipient = models.ForeignKey(CorpRosterMember, on_delete=models.CASCADE, blank=False)
    subject = models.CharField(max_length=256, blank=False)
    body = models.TextField()
    date = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return self.subject


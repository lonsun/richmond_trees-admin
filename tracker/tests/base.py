from datetime import date

from django.test import TestCase, override_settings

from ..models import AdoptionRequest, Planting, Tree, User, Zone

DATASTAR = {"Datastar-Request": "true"}


@override_settings(
    SECURE_SSL_REDIRECT=False,
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
    STORAGES={"staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"}},
)
class AppTestCase(TestCase):
    """Starts with a signed-in user, one adoption request and one planting."""

    @classmethod
    def setUpTestData(cls):
        cls.user = User(
            username="ana",
            email="ana@example.com",
            first_name="Ana",
            last_name="Lopez",
            is_active=True,
        )
        cls.user.set_password("benrocks1")
        cls.user.save()
        cls.zone = Zone.objects.create(name="North")
        cls.tree = Tree.objects.create(common_name="Bay Laurel")
        cls.request = cls.make_request()
        cls.planting = cls.make_planting()

    def setUp(self):
        self.client.force_login(self.user)

    @classmethod
    def make_request(cls, **values):
        defaults = {
            "received_on": date(2015, 1, 1),
            "house_number": 123,
            "street_name": "Happy St.",
            "city": "Richmond",
            "state": "CA",
            "zip_code": "94804",
            "owner_first_name": "Bob",
            "owner_last_name": "Jones",
            "zone": cls.zone,
            "completed": False,
            "created_by": cls.user,
        }
        return AdoptionRequest.objects.create(**defaults | values)

    @classmethod
    def make_planting(cls, **values):
        defaults = {
            "adoption_request": cls.request,
            "tree": cls.tree,
            "planted_on": date(2015, 1, 1),
            "created_by": cls.user,
        }
        return Planting.objects.create(**defaults | values)

    @classmethod
    def make_maintenance(cls, planting=None, **values):
        defaults = {
            "maintenance_date": date(2016, 1, 1),
            "status_code": "A",
            "diameter_breast_height": "2",
            "created_by": cls.user,
        }
        return (planting or cls.planting).maintenance_records.create(**defaults | values)

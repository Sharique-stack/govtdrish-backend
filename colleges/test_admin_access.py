from django.contrib import admin
from django.contrib.auth.models import Group, User
from django.test import RequestFactory, TestCase

from .models import (
    College, CollegeFact, CollegePhoto, CollegeSource, Course, Cutoff, Exam, Lead, Placement, Ranking, Stream,
)

EDITOR_PERMS = {f"{action}_{model}" for action in ("view", "add", "change")
                for model in ("college", "collegesource", "course", "ranking", "cutoff", "stream", "exam",
                              "collegephoto", "placement", "collegefact")}


class AdminAccessTests(TestCase):
    def editor(self):
        user = User.objects.create_user("editor-test", password="x", is_staff=True)
        user.groups.add(Group.objects.get(name="College editors"))
        return User.objects.get(pk=user.pk)  # fresh object, no permission cache

    def request_for(self, user):
        request = RequestFactory().get("/admin/")
        request.user = user
        return request

    def test_group_has_exactly_view_add_change_on_college_tables(self):
        perms = Group.objects.get(name="College editors").permissions.values_list("codename", flat=True)
        self.assertEqual(set(perms), EDITOR_PERMS)

    def test_editor_can_edit_colleges_but_not_see_leads(self):
        request = self.request_for(self.editor())
        self.assertTrue(admin.site._registry[College].has_change_permission(request))
        self.assertFalse(admin.site._registry[Lead].has_view_permission(request))

    def test_editor_cannot_delete(self):
        self.assertFalse(self.editor().has_perm("colleges.delete_college"))

    def test_college_admin_shows_its_related_tables_inline(self):
        inlines = [inline.model for inline in admin.site._registry[College].inlines]
        self.assertEqual(inlines, [CollegeSource, Ranking, Course, CollegePhoto, Placement, CollegeFact])

    def test_new_tables_are_registered(self):
        for model in (Ranking, Cutoff, Stream, Exam):
            self.assertIn(model, admin.site._registry)

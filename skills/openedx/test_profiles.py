"""Every profile follows the contract in profiles/README.md. Run: python3 test_profiles.py"""

import glob
import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PROFILES = os.path.join(HERE, "profiles")


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class TestProfiles(unittest.TestCase):
    def setUp(self):
        self.contract = read(os.path.join(PROFILES, "README.md"))
        table = self.contract.split("## The contract")[1]
        self.sections = [name for name in re.findall(r"^\| ([A-Z][A-Za-z ]+) \|", table, re.M) if name != "Section"]
        self.profiles = [p for p in glob.glob(os.path.join(PROFILES, "*.md")) if not p.endswith("README.md")]

    def test_each_profile_has_every_section_in_order_and_none_is_empty(self):
        self.assertEqual(len(self.sections), 8)
        self.assertTrue(self.profiles)
        for path in self.profiles:
            parts = re.split(r"^## (.+)$", read(path), flags=re.M)
            self.assertEqual(parts[1::2], self.sections, path)
            for name, text in zip(parts[1::2], parts[2::2]):
                self.assertTrue(text.strip(), f"{path}: {name}")

    def test_each_profile_is_listed(self):
        for path in self.profiles:
            self.assertIn(f"({os.path.basename(path)})", self.contract)

    def test_each_workflow_stands_on_its_own(self):
        skills = os.path.dirname(HERE)
        pages = {name: read(os.path.join(skills, name, "SKILL.md")) for name in ("openedx", "opensource")}
        self.assertNotIn("opensource/SKILL.md", pages["openedx"])
        self.assertNotIn("openedx/SKILL.md", pages["opensource"])
        self.assertNotIn("ticket workflow", pages["opensource"])
        for name, page in pages.items():  # what the checker and the hook ask for is explained on both
            for word in ("publish_approval", "plan_sha256", "verification.json", "failed_before", "waivers", "save_task.py", "stage.py"):
                self.assertIn(word, page, name)

    def test_the_open_source_workflow_gets_no_tutor_rules(self):
        skills = os.path.dirname(HERE)
        page = read(os.path.join(skills, "opensource", "SKILL.md"))
        guidelines = read(os.path.join(skills, "guidelines", "SKILL.md"))
        followed = guidelines.split("## Tests")[1].split("## Reviewing")[0]  # it skips the Code section
        for word in ("tutor dev", "tutor config", "TUTOR_ROOT", "lms.envs", "Studio", "openedx-dev", "Tutor `"):
            self.assertNotIn(word, page)
            self.assertNotIn(word, followed)
        for name in ("review", "guidelines"):
            self.assertIn("not Open edX", read(os.path.join(skills, name, "SKILL.md")), name)

    def test_the_workflow_has_no_commands_of_one_project_type(self):
        text = read(os.path.join(HERE, "SKILL.md"))
        for word in ("tutor dev", "tutor config", "TUTOR_ROOT", "lms.envs", "Studio", "code:e2e"):
            self.assertNotIn(word, text)


if __name__ == "__main__":
    unittest.main()

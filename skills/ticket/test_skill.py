"""The ticket skill, SKILL.md and tutor.md, agrees with itself and with the scripts. Run: python3 test_skill.py"""

import os
import re
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_memory  # noqa: E402
import check_task  # noqa: E402
import feedback  # noqa: E402


def read(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return f.read()


class TestSkill(unittest.TestCase):
    def test_tutor_md_has_every_section_and_none_is_empty(self):
        parts = re.split(r"^## (.+)$", read("tutor.md"), flags=re.M)
        self.assertEqual(parts[1::2], ["Detect", "Safety", "Risk", "Discover", "Research", "Commands", "Checks", "End to end"])
        for name, text in zip(parts[1::2], parts[2::2]):
            self.assertTrue(text.strip(), name)

    def test_the_workflow_explains_what_the_checker_and_the_hook_ask_for(self):
        self.assertIn("${CLAUDE_SKILL_DIR}/evidence.md", read("SKILL.md"))
        page = read("SKILL.md") + read("evidence.md")
        for word in ("publish_approval", "plan_sha256", "verification.json", "failed_before", "waivers", "save_task.py", "stage.py",
                     "check_memory.py", "evidence.py", "baseline_run", "baseline_note", "no_test", "review.json", "## Memory consulted", "lesson.md", "corrections.md", "- plugin: ", "Plugin problems"):
            self.assertIn(word, page)

    def test_every_outcome_the_checker_accepts_is_explained(self):
        page = read(os.path.join(os.pardir, "knowledge", "SKILL.md"))
        table = {name.lower() for name in re.findall(r"^\| ([A-Z][a-z ]+) \|", page, re.M)} - {"outcome"}
        self.assertEqual(table, check_task.OUTCOMES)

    def test_every_type_of_note_is_explained(self):
        page = read(os.path.join(os.pardir, "knowledge", "SKILL.md"))
        line = re.search(r"^ +type: (.+)$", page, re.M).group(1)
        self.assertEqual(set(line.split(" | ")), check_memory.TYPES)
        self.assertIn("## Make a procedure", page)

    def test_the_review_hands_over_to_a_step_that_exists(self):
        review = read(os.path.join(os.pardir, "review", "SKILL.md"))
        self.assertIn("${CLAUDE_SKILL_DIR}/../ticket/SKILL.md", review)
        self.assertIn('"On resume" in its step 2', review)
        step_2 = read("SKILL.md").split("\n## 2. ")[1].split("\n## 3. ")[0]
        self.assertIn("**On resume,**", step_2)
        self.assertIn("`/openedx:review` handed", step_2)

    def test_feedback_hands_over_to_the_ticket_and_asks_first(self):
        page = read(os.path.join(os.pardir, "pr-feedback", "SKILL.md"))
        for word in ("${CLAUDE_SKILL_DIR}/../ticket/feedback.py", '"On resume" in its step 2', "Until step 3 has the developer's answer, change nothing",
                     "push_approval", "<task folder> --session ${CLAUDE_SESSION_ID}", "feedback_watch.py\" watch", "feedback_watch.py\" stop",
                     *(f"`{name}`" for name in (*feedback.CLASSES, *feedback.DECISIONS, "build", "research", "plan"))):
            self.assertIn(word, page)
        # A comment that arrives must not limit a session that does something else: it joins the ticket only after the answer.
        self.assertGreater(page.index("<task folder> --session ${CLAUDE_SESSION_ID}"), page.index("## 3. Show it and ask"))
        self.assertIn("`/openedx:pr-feedback` did", read("SKILL.md").split("**On resume,**")[1].split("\n\nRead the project's")[0])

    def test_the_review_goes_on_to_the_fix_without_asking(self):
        review = read(os.path.join(os.pardir, "review", "SKILL.md"))
        self.assertIn("go on to step 5 in the same turn, without asking", review)
        self.assertNotIn("After a yes to fix", review)
        self.assertIn("Post nothing until the developer says yes", review)

    def test_a_review_ends_with_settled_findings_and_not_with_a_list(self):
        review, page = read(os.path.join(os.pardir, "review", "SKILL.md")), read("evidence.md")
        for word in ('evidence.py" findings <task folder>', "says COMPLETE", "`evidence.md`", "never a new worktree"):
            self.assertIn(word, review)
        self.assertNotIn("List the minor ones as not fixed", review)
        settle = page.split("### Settle each finding")[1].split("\n## ")[0]
        for word in ("`accepted`", "`rejected`", "`duplicate`", "`left`", "in a line the change already touches", "belongs to a finding", "COMPLETE", "what blocks it"):
            self.assertIn(word, settle)
        step_6 = read("SKILL.md").split("## 6.")[1].split("## 7.")[0]
        self.assertIn("settle each as `evidence.md` says", step_6)

    def test_the_review_asks_before_it_pushes_what_a_reviewer_asked_for(self):
        part = read(os.path.join(os.pardir, "review", "SKILL.md")).split("**A fix that a reviewer asked for**")[1]
        for word in ('feedback.py" sync "$PWD" --pr <link>', 'feedback.py" save <task folder>', '"decision": "fix"', "push_approval", "ask whether to push",
                     "Without such a fix, push without asking"):
            self.assertIn(word, part)
        self.assertLess(part.index("sync"), part.index("push_approval"))

    def test_the_review_goes_on_to_the_answers(self):
        review, feedback = (read(os.path.join(os.pardir, name, "SKILL.md")) for name in ("review", "pr-feedback"))
        self.assertIn('go on with "Answer the reviewers"', review)
        self.assertNotIn("offer `/openedx:pr-feedback` to answer", review)
        answers = feedback.split("## 6. Answer the reviewers")[1]
        for word in ("VERIFIED", "ask which to post", "the test that shows it"):
            self.assertIn(word, answers)

    def test_the_review_takes_over_the_developers_own_pull_request(self):
        self.assertIn("${CLAUDE_SKILL_DIR}/../ticket/adopt.md", read(os.path.join(os.pardir, "review", "SKILL.md")))
        page = read("adopt.md")
        for word in ("isCrossRepository", "review/<number>", "HEAD:refs/heads/<branch>", "never force", "author is the developer"):
            self.assertIn(word, page)

    def test_a_fix_that_changes_behaviour_is_researched_first(self):
        """A fix built without it was wrong three times: nobody had looked at who else deletes, reads or refers to the record."""
        research = read("adopt.md").split("- **Research:**")[1].split("- **Plan:**")[0]
        self.assertIn("run the `openedx:research` skill", research)
        self.assertIn("only when", research)
        agent = read(os.path.join(os.pardir, os.pardir, "agents", "tutor-research-agent.md"))
        self.assertIn("    ## Data\n", agent)
        for word in ("creates", "changes", "deletes", "reads", "refers to"):
            self.assertIn(word, agent.split("**List who touches the data")[1].split("\n8. ")[0])
        self.assertIn("- **Data:**", read("SKILL.md").split("**Plan.**")[1].split("## 4. ")[0])
        self.assertIn("`research` when a fix changes behaviour", read("SKILL.md").split("**On resume,**")[1].split("\n\nRead the project's")[0])

    def test_research_says_who_ends_up_worse_and_the_plan_settles_it(self):
        """Two tickets looked only at the case that goes well: a certificate could be taken away, and a paid course could become free."""
        agent = read(os.path.join(os.pardir, os.pardir, "agents", "tutor-research-agent.md"))
        self.assertIn("    ## Outcomes\n", agent)
        self.assertIn("**Follow what a save sets off:**", agent)
        for word in ("from this ticket's code, not from a fixed list", "roles", "status", "before the change, and after", "the opposite case"):
            self.assertIn(word, " ".join(agent.split("**Say what each person ends up with.**")[1].split("\n10. ")[0].split()))
        page = read("research.md").split("## Outcomes")[1].split("## Not checked")[0]
        self.assertIn("ask the developer", page)
        self.assertIn("Outcomes", read("adopt.md").split("- **Plan:**")[1])

    def test_research_reads_the_old_behaviour_and_leaves_no_fact_unchecked(self):
        page = read("research.md")
        for name in ("SKILL.md", "adopt.md"):
            self.assertIn("${CLAUDE_SKILL_DIR}/research.md" if name == "SKILL.md" else "`research.md`", read(name), name)
        for word in ("## Not checked", "U-01", "waiver", "old code"):
            self.assertIn(word, page)
        agent = read(os.path.join(os.pardir, os.pardir, "agents", "tutor-research-agent.md"))
        self.assertIn("    ## Old behaviour\n", agent)
        self.assertIn("back to `research`", read("evidence.md").split("### Settle each finding")[1].split("## verification.json")[0])

    def test_a_resumed_ticket_saves_its_session_first(self):
        self.assertIn("stage.py\" <task folder> --session ${CLAUDE_SESSION_ID}", read("SKILL.md").split("**On resume,**")[1].split("2. If")[0])

    def test_the_page_does_not_grow(self):
        """After a compaction only its start is kept: what one step needs goes in a page of its own."""
        self.assertLess(len(read("SKILL.md").split()), 4250)

    def test_every_field_and_result_the_checker_knows_is_explained(self):
        page = read("evidence.md")
        for word in ("not_end_to_end", "no_test", "baseline_note", "baseline_run", "failed_before", *check_task.RESULTS):
            self.assertIn(f"`{word}`", page)

    def test_a_merged_pull_request_completes_the_ticket(self):
        self.assertIn("`COMPLETED`", read("SKILL.md").split("**On resume,**")[1].split("\n\nRead the project's")[0])

    def test_the_whole_suite_runs_after_the_review(self):
        step = read("SKILL.md").split("**Stage `check`:**")[1].split("**Stage `e2e`,**")[0]
        self.assertLess(step.index("**Review:**"), step.index("**Tests, lint, migrations,**"))
        self.assertLess(step.index("**Try to break it:**"), step.index("**Tests, lint, migrations,**"))

    def test_end_to_end_runs_in_a_context_of_its_own(self):
        """Without the fork, Claude Code leaves out `model: sonnet` when the ticket runs the skill. A fork cannot ask, and sees no conversation."""
        page = read(os.path.join(os.pardir, "e2e", "SKILL.md"))
        header = page.split("---")[1]
        for line in ("model: sonnet", "context: fork", "background: false"):
            self.assertIn("\n" + line + "\n", header)
        self.assertIn("$ARGUMENTS", page)
        self.assertIn("You cannot ask the developer", page)
        self.assertNotIn("ask the developer.\n", page)

    def test_tutors_commands_are_only_in_tutor_md(self):
        page = read("SKILL.md")
        self.assertIn("${CLAUDE_SKILL_DIR}/tutor.md", page)
        for word in ("tutor dev", "tutor config", "TUTOR_ROOT", "lms.envs", "Studio", "openedx:e2e"):
            self.assertNotIn(word, page)


if __name__ == "__main__":
    unittest.main()

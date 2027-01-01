# Take over a pull request that was opened by hand

`/openedx:review` reads this page when it wants to fix a pull request that no task folder names. It gives the pull request a task folder, so that
the fixes go through the ticket workflow like any other.

## 1. May it be taken over?

    gh pr view <link> --json number,url,title,body,state,author,isCrossRepository,baseRefName,headRefName,headRefOid,closingIssuesReferences
    gh api user --jq .login
    gh repo view <owner>/<repo> --json viewerPermission

Only when all of this holds. Otherwise change nothing, say which one does not hold, and offer to post the findings:

- it is open, and its author is the developer: the login of the second command;
- its branch is in the repository itself (`isCrossRepository` is false), and the permission is `WRITE`, `MAINTAIN` or `ADMIN`;
- the repository is Open edX, as step 1 of the ticket workflow says.

Then `git fetch origin` in the repository's checkout, and look for two things. Ask before going on when you find one:

- commits on the branch by somebody else (`git log --format='%h %an %s' origin/<base>..origin/<branch>`);
- commits in the developer's checkout that are not pushed (`git log origin/<branch>..<branch>`): the fix would be made without them.

## 2. Make the task folder

`<repository>-<pull request number>`: GitHub never gives an issue the same number. Follow steps 1 to 4 of the ticket workflow, with these differences:

- **Define:** `ticket` is the issue it closes, or else the pull request. `pr` is the pull request, `fork` is `false`, and `author_association` is
  `DEVELOPER`: the developer wrote it. The requirements are what its text and its issue say it does, and one for each finding to
  fix. The risk is that of the whole pull request, not only of the fixes.
- **Research:** read `research.md`, next to this page, then run the `openedx:research` skill for the fixes, all in one call: each finding, the fix you have in mind, and the stored data it rests
  on. The review read the change that is written, not the fix that is not. Skipped, with that reason, only when every fix is to docs or tests.
- **Plan:** short: what the pull request does, each finding with its fix and its test, the Data and Outcomes tables of the research, `## Not checked` and `## Memory consulted`. At high risk, ask the
  developer once, in this session, to approve it, and say in the question that the ticket's reporter is not asked. After the yes, `reporter_answer` is
  "skipped by developer: their own pull request".
- **Worktree:** from the branch as it is on GitHub, under a local name of its own, because the developer may have the branch checked out:

      git -C <repo> worktree add --no-track -b review/<number> <workspace>/.worktrees/<repo>-<number> origin/<branch>
      git -C <worktree> merge-base origin/<base> HEAD
      git -C <worktree> rev-list --first-parent <that commit>..HEAD

  Save `branch` as the pull request's branch, not `review/<number>`; `base` as the commit of the second command; `head` as the worktree's HEAD; and
  `commits` as the list of the third: they are the developer's own, already on the pull request.

## 3. Fix, check and push

Steps 5 and 6 as they are. The code is already there, so the failing run of each requirement's test is made in a checkout of `worktree.base`, as
`evidence.md` says. The checks and end to end cover the whole pull request, not only the fixes. In step 7 the pull request exists: do not
open one, and leave its title and text alone. Push with exactly this, in a command of its own:

    git -C <worktree> push origin HEAD:refs/heads/<branch>

If Git refuses it because the branch has moved, stop and show the new commits; never force. At the end, show the proof table in the session, and tell the
developer to `git pull` in their own checkout before they go on.

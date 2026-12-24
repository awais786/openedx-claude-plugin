# Rules for contributing to other people's projects

A profile's Contribution section points here. It is not a profile.

**In step 1, before any research,** read `CONTRIBUTING`, the PR template, the README and the issue, and put this table in the plan:

| Question | Yes, no or unknown, with where it says so |
|---|---|
| Is the issue open, and accepted by a maintainer? | |
| Is someone assigned, working on it, or is there a pull request, also one that does not name the issue? | |
| Are outside contributions accepted, and do they get merged? | |
| Is AI-assisted work allowed? Must it be disclosed? | |
| Is a CLA or DCO sign-off needed? | |

Set `state` to `BLOCKED` and stop when AI-assisted work or outside contributions are not allowed, or when someone else is on it.
Unknown is not a yes: name each unknown when you ask for the plan's approval. Only the developer can sign a CLA or a DCO.

**In step 7,** everything is public and in the developer's name, so ask first, once, showing the title, the full text and the diff's
size: may I fork, push and open the draft pull request? After the yes: `gh repo fork <owner>/<repo> --clone=false` if there is no
fork, push the branch to the fork, and `gh pr create --draft --repo <owner>/<repo> --head <login>:<branch>`. Follow the project's
template and commit style, and disclose AI help when the rules ask for it. Never comment on the issue without a yes.

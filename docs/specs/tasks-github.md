# Tasks and GitHub issues

Status: Built in #35.

## What the owner asked for

The task list of a project should be tied to the issues and milestones of its GitHub repository, so that the plan on
GitHub and the list in the panel are the same thing.

## Before #35

- A project has a private list of tasks in `~/.ws/state.json`: a text, done or not, "hot", and when it was added.
  `task_op` writes it, `apps/tasks.jsx` shows it, and "Give it to Claude" puts the text into Claude's box.
- The panel knows the repository of a project (`git_info` reads it from `origin`) and already talks to GitHub through
  `gh`: the list of repositories, the build runs and `gh pr create`. It knows nothing about issues or milestones.

## The design

**One home for each item.** An issue lives on GitHub and the panel shows it. A task lives in the panel. Nothing is
kept in two places, so there is nothing to keep in step and nothing that can disagree. A task becomes an issue by
moving: the issue is made, and the task is removed.

### On the Tasks screen of a project

For a project whose `origin` is on GitHub, with GitHub connected, the screen has two parts:

1. **Issues**, grouped by open milestone in the order of their due dates, then "No milestone" (which also holds the
   open issues of a closed milestone). Each milestone shows its
   title, how many of its issues are closed out of all, and its due date if it has one. Each issue shows its number,
   title and labels.
2. **Notes**: the private list of today, unchanged.

A project without a GitHub repository, or with GitHub not connected, shows only the list of today. When GitHub is
not connected, one line says so and leads to Settings.

### What can be done with an issue

| Action | What happens |
|---|---|
| Give it to Claude | Claude's box gets: the number, the title, the link, and a line that asks for a branch for this issue and a pull request that says `Closes #N` |
| Open on GitHub | The issue's page, in a new tab |
| Close | Asks first. Then the issue is closed through `gh api` |
| New issue | Title, text, and a milestone from the list of open ones |

Closed issues are not listed, so there is no button to reopen one: that is done on GitHub. The panel's API has
`issue.reopen`, but nothing on the page calls it.

### What can be done with a note

All of today, and one more: **Make it an issue**. It asks for the milestone, makes the issue with the note's text as
the title, and removes the note when GitHub has answered with the new number. If GitHub refuses, the note stays. A note
longer than a title may be (200 characters) is also written whole into the issue's text.

### On the "all tasks" screen

Unchanged in this first version. It shows the notes only: counts of open issues there would mean one request to GitHub
per project on every look.

## How it is built

- `issues(name)` in the "git and GitHub" part of `src/ws.py`, through `gh_json`: the open milestones (at most 100) and
  the open issues, two pages of 100 from a list that GitHub mixes with pull requests, which are dropped. The answer is kept for 60 seconds per project, like the list
  of repositories, and dropped at once when the panel itself changes an issue.
- `issue_op(name, op, d)`: `new`, `close`, `reopen`. The repository always comes from `git_info`, never from the page.
  A number from the page must be a whole number. A title is cut at 200 characters and a text at 20 000.
- Read through `/api/issues?p=`, written through `issue.new`, `issue.close`, `issue.reopen` and `task.issue`.
- An error from GitHub is shown in the answer's `error`, as the build runs do, and the notes still show.
- `src/demo/demo.js` gets the same answers with made-up issues and milestones.
- The list on the page is `apps/issues.jsx`, shown by `apps/tasks.jsx`.
- Every text in both languages.

## What it does not do

- It does not edit an issue's text, labels or people, and does not make or change milestones: GitHub's own page does
  that, and it is one tap away.
- It does not copy issues into the panel's own file.
- It does not close an issue by itself. A merged pull request with `Closes #N` does that on GitHub.

## Done when

On a project with a GitHub repository: the issues show under their milestones with the right counts; a new issue made
in the panel is on GitHub under the chosen milestone; a note made into an issue is gone from the notes and is on
GitHub; closing works and asks first; "Give it to Claude" fills Claude's box. On a project without
GitHub the screen is as it is today. A check in `checks/` with a stand-in `gh` covers the list, the grouping, each
action, a refused request and a missing `gh`. The screen also has to be looked at, at 390 px, in both languages, light
and dark.

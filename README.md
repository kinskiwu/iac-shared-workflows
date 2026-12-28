# iac-shared-workflows

My coding agents write infrastructure code, and I'm the one who reviews and applies it. I wanted to do that on the pull request, without running a server or giving an agent a cloud key.

So I built two GitHub Actions workflows that any of my repos can call. One runs [OpenTofu](https://opentofu.org/) or [Terraform](https://developer.hashicorp.com/terraform) plan from a comment, and the other runs apply. They're made for one person who owns their repos. If that's you too, feel free to use them.

## How it works

```mermaid
%%{init: {'theme':'base','themeVariables':{'primaryColor':'#ffffff','primaryTextColor':'#1f2328','primaryBorderColor':'#57606a','lineColor':'#7d8590','clusterBkg':'#eef1f4','clusterBorder':'#7d8590','titleColor':'#1f2328','edgeLabelBackground':'#eef1f4','useGradient':false,'dropShadow':'none'},'themeCSS':'.edgeLabel rect, .edgeLabel .background {opacity: 1 !important; fill-opacity: 1 !important;}','flowchart':{'htmlLabels':false,'wrappingWidth':760}}}%%
flowchart TB
    subgraph card[" "]
        direction TB
        ask(["Owner reads the code change<br/>and comments /plan"])
        plan["Plan workflow works out what would change,<br/>without changing anything"]
        reply["Reply shows the plan<br/>and an /apply line for exactly that plan"]
        approve(["Owner reads the plan, approves the<br/>pull request, and comments the /apply line"])
        gate{{"Check 1: is this commit the newest, up to date<br/>with main, and approved by the owner?"}}
        again["Apply workflow plans again"]
        same{{"Check 2: are the changes the same<br/>as in the plan the owner read?"}}
        apply["Workflow makes the changes,<br/>then checks that none are left"]
        merge(["Owner merges the pull request"])
        stop["Stop: nothing is applied,<br/>and a reply says why"]

        ask --> plan --> reply --> approve --> gate
        gate -- "no" --> stop
        same -- "no" --> stop
        gate -- "yes" --> again --> same
        same -- "yes" --> apply --> merge
    end

    classDef card fill:#ffffff,stroke:#d0d7de
    classDef person fill:#fff3c4,stroke:#7a5c00,stroke-width:3px,color:#1f2328
    classDef halt fill:#ffe3e0,stroke:#a40e26,stroke-width:2px,stroke-dasharray:6 4,color:#1f2328
    class ask,approve,merge person
    class stop halt
    class card card
```

The rounded boxes are you, the repo's owner. The rest is automatic, and nobody else's comments count.

**Two checks stop an apply you didn't review.** The first needs the newest commit, your approval, and an up-to-date branch without conflicts. The second plans again, and stops if [the changes differ](docs/threat-model.md#the-fingerprint) from the ones you read.

If you opened the pull request, your `/apply` comment counts as the approval.

## What it looks like

Comment on a pull request:

```text
/plan alpha
```

Here, `alpha` is a **target**: the name you give one folder of OpenTofu or Terraform code. You get an eyes reaction, then a reply like this:

```text
Plan: alpha @ 3f2a1c9
3 to add, 0 to change, 0 to destroy.

<plan text, collapsed>

To apply this exact plan, comment:

/apply alpha 3f2a1c9d0b6e4a8f7c215d9e3b0a6f4c8d2e1b7a 4d370c49b4b7ff0c
```

Paste the last line back as a new comment to apply it. The two codes are the commit and a fingerprint of the changes. The workflow plans again first, and stops if the changes no longer match.

## What works today

**It isn't ready for real infrastructure.** You can try the whole flow with code that needs no credentials, such as the [test fixtures](tests/fixture).

- **Google Cloud sign-in and vendor secrets** are built for v0.2, which isn't released. They [ran in one real project](docs/design.md#live-tests).
- **State** isn't kept between runs unless your code sets up a remote backend.
- **Terraform** needs v0.2, and you [choose it per target](docs/setup.md#use-terraform). Terragrunt is planned for v0.3.

## Before you use it

**A pull request's code runs during `/plan`, before anyone approves it.** Read the diff first, then comment. Plan output comes from that same code, so don't trust the reply alone.

**A comment made with your login or token counts as yours.** Give each agent its own GitHub App, which acts as a separate bot account.

**Plan text on a public repo is public.** Keep private data out of it.

**If a cloud already trusts your repo's GitHub tokens, check that trust first.** Pull request code can request one of those tokens.

**Only you can run `/plan` and `/apply`.** Everyone else's comments are ignored, your agents' included. [Who can run the workflows](docs/threat-model.md#who-can-run-the-workflows) lists the gaps.

## Start here

You need a repo on a personal account, and GitHub Pro if the repo is private.

**Your first step: open [Set up a repo](docs/setup.md).** It takes you to your first `/plan` reply.

## Make a change

1. Read the diff.
2. Comment `/plan` and read the reply.
3. Approve the pull request. If you opened it, skip this, because GitHub doesn't let you approve your own. It then [can't merge under the setup ruleset](docs/setup.md#3-protect-your-default-branch).
4. Copy the apply line from the reply by `github-actions` and comment it.
5. **Merge as soon as you see `Applied`.** Until then, your default branch doesn't match what's live.

Finish one pull request before you plan the next. Nothing locks a target between them.

### Comments

| Comment | What it does |
|---|---|
| `/plan` | Plans every target |
| `/plan <target>` | Plans one target |
| `/apply <target> <commit> <fingerprint>` | Applies one target, if the changes still match |

Put the command first, in lowercase, in a new comment. Edited comments don't count.

If you get no reply, or one you didn't expect, see [troubleshooting](docs/troubleshooting.md).

## Learn more

- [Google Cloud](docs/google-cloud.md): sign in with no stored key, and load vendor keys
- [Design](docs/design.md): how it works, what's tested, what comes next and why I didn't use Atlantis
- [Threat model](docs/threat-model.md): what can go wrong and what stops it
- [Changelog](CHANGELOG.md): what each release changes

To work on this repo, [activate mise](https://mise.jdx.dev/getting-started.html), run `mise install` once, then run `mise run check` before you push.

## License

[MIT](LICENSE)

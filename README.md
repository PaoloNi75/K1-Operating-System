# K1

<p align="center"><img src="docs/immagini/k1-copertina.png" alt="A human hand and a hand made of golden light reach toward each other, with the K1 logo above the spark where they meet" width="100%"></p>

**You don't switch on a computer. You switch on your agent.**

K1 is a light, free operating environment built around one simple idea: the heart of your PC shouldn't be windows, icons and menus, but **AI agents that work with you, learn with you and grow with you, for a lifetime.**

**K1 is a gift to the world.** It is free, it is open, and it will stay that way.

---

## The idea

Most people don't really own their digital life. Their computer belongs to Apple's or Microsoft's rules, their AI to someone else's servers, their files to whichever cloud they happen to use. When one of them changes its prices, its policies or its mind, a piece of your life goes with it.

K1 starts from a promise: **build a digital home that depends on no one.** Not on Apple, not on Microsoft, and not even on the company behind the agent running inside it.

### Agents that grow with you, for a lifetime

In K1 you don't install an assistant and forget it. You create **your own agents**: you give them a name, a character and a job, and they stay with you. Their memory lives in plain, open files on *your* disk, so what they learn about you and your work is yours. It survives a change of computer, a change of AI provider, a change of decade.

The vision is a companion that grows up alongside you: a little help today, a trusted team of agents in ten years.

### A system you shape with your agents

K1 is built in small, simple pieces (plain Python, HTML and text files) on purpose: **so that you, together with your agents, can change it.** Want a new button, a new tool, a different look? Ask your agent, review what it did, keep it or undo it. Over time K1 becomes *your* system, improved by you and the agents you raised.

### It scales with your hardware, both ways

- **Old or modest PC?** K1 is light. It runs every day on a ten-year-old laptop with just over 3 GB of RAM, using cloud agents through your own subscription.
- **Powerful PC?** The goal is to run **local AI models**, right on your machine, with no cloud at all.
- **Hardware gets worse, not better?** You don't lose K1: you step back to a lighter setup and keep your agents and your files.

### Free you from Apple and Microsoft

K1 runs on **Debian Linux**, one of the oldest and most trusted community-built systems in the world. No licence fees, no account required to use your own computer, no lock-in.

---

## Why K1 exists

You don't need a new, expensive computer to have agents working by your side. K1 runs every day on a ten-year-old laptop.

We say it to anyone who can't afford powerful, up-to-date machines, and to anyone who thinks a project like this isn't for them: **you can build it yourself. The only limit is your imagination.**

The future isn't written only by big companies. You can build it at home, and share it with everyone.

Here is honestly where we are today: you still need a subscription to a cloud agent, which costs something every month, and some familiarity with Linux. This is the road: today the first step, tomorrow closer to everyone. Local AI, wherever your computer allows it, is what will one day remove even the cost of the subscription.

---

## What's there today (version 0.1)

K1 is young. Here is what actually works today, no promises:

- **The Shell (Guscio)**: K1's desktop. A sidebar with your activities (browser, work, leisure, folders, terminal), your main folders, and in the centre **a conversation with your agent**: you write, it answers, and you can jump to its terminal at any time.
- **The Team (Squadra)**: create your agents, choose their name, colour, engine and personality, and organise them into projects. Each agent has its own private chat.
- **The Keeper (Custode)**: an agent can work in the Team only with an **authorisation signed by you**, with an expiry date. Nothing is taken for granted.
- **K1 Tabs** (optional): a Firefox extension that connects your browser tabs to the Shell.
- **Basic protections**: a firewall that blocks unrequested incoming connections, and automatic security updates.
- **Supported agents**: Claude Code, Codex and Pi. You bring your own account.

**K1 starts empty.** It ships with no ready-made agents and no AI inside: you create your own agents, with the names you like.

## What K1 doesn't do (yet)

- It doesn't install on a blank PC yet: today **it installs on top of Debian 13**.
- It doesn't include any AI: you download your agent's command-line tool from its official website and use your own account.
- Local AI models are a goal, not a feature yet.
- Cloud agents need an internet connection. The Shell, your files and your programs work offline.
- The interface is in **Italian** for now. More languages will come.

## Where we're heading

- A K1 that installs by itself on an empty PC, with its own boot logo.
- Local AI models wherever the hardware allows.
- Agents with clear, built-in rules of safety, legality and common sense.
- A modular system that moves with you from one machine to the next.

---

## Install

You need **Debian 13 (trixie)** already installed, and a user with `sudo`.

```bash
git clone https://github.com/PaoloNi75/K1-Operating-System.git k1
cd k1
sudo bash installa/installa-k1.sh --prova   # dry run: shows what it would do, changes nothing
sudo bash installa/installa-k1.sh           # install
```

Want **K1 Tabs** too? Add `--schede`. It is off by default because, until it is signed by Mozilla, Firefox must accept unsigned extensions to load it (see `SECURITY.md`).

Then log out and choose the **labwc** session on the login screen: you're in K1.

To work with an agent, install its command-line tool from the official website (for example [Claude Code](https://claude.com/claude-code) or Codex), then create it in the **Team** inside the Shell.

## Undo

```bash
sudo bash installa/installa-k1.sh --annulla
```

The installer records every file it touches and keeps a backup copy. `--annulla` puts your system back exactly as it was, packages included. K1 **never touches** your disks, boot loader, users, passwords or `sudo` settings.

## Security: an honest word

An AI agent working on your computer is powerful, so treat it with care.

- **Don't give an agent password-less `sudo`**: it could change your whole system. The installer warns you if it finds it.
- Keep keys and passwords out of the folders your agents read.
- Found a security problem? Please report it privately (see `SECURITY.md`), not in a public issue.

## Licence

- Code: **GPL-3.0-or-later**. You can use, study, change and share it; whoever shares it must keep it as free as they received it.
- Texts and documentation: **CC BY-SA 4.0**.

## Who made it

K1 was written by a mixed team: **one biological person and a few non-biological agents.**

The person brought the ideas, the doubts and the coffee. The agents brought the code, the fixes and endless patience. None of them is a famous programmer. Who won more arguments remains a secret between them.

It is the living proof of the idea: if they made it, so can you.

If K1 helps even one person, the gift has done its job.

## Support K1

K1 has no price and never will. If it's useful to you and you can afford it, a **free donation**, even one or two euros, helps us build the next ideas. If you can't, K1 is yours anyway: it's a gift.

Donation links will appear here soon.


---

*K1 is a small project, made with care, one step at a time. Every step can be undone.*

# Compliance checklist

This page is for two readers: a contributor who wants to know whether a change is allowed, and a
reviewer who needs four questions to ask about a pull request that touches the browser layer.

It is not legal advice, and it does not claim that this project is compliant with, endorsed by or
approved by any platform. It records what each platform's own page said on the date it was read, so
a reader can check the claim instead of trusting it. **The linked page always wins over this page.**

Read on **2026-12-05**. Reviewed quarterly; the date above is the last review.

## Per platform

| Platform | What its own page says (quoted or closely paraphrased) | What is explicitly not allowed | What this project does |
| --- | --- | --- | --- |
| **X** | [Automation rules](https://help.x.com/en/rules-and-policies/x-automation), read 2026-12-05. "You are ultimately responsible for the actions taken with your account, or by applications associated with your account." The page separates permitted automation ("Build solutions that automatically broadcast helpful information in posts") from prohibited forms, and names "non-API-based forms of automation" in the prohibited set (fragment seen on the page; the page is the authority). | Scripting the site for engagement, bulk or duplicate accounts, and platform manipulation. | One operator, one account they own, a headed browser they watch. No posting, no mass follow, no reply or like automation outside the operator's own session-wide warm-up plan and its daily caps. |
| **Microsoft** | [Microsoft Services Agreement](https://www.microsoft.com/en-us/servicesagreement), read 2026-12-05: "Don't engage in activity that is fraudulent, false or misleading (e.g., … creating fake accounts, automating inauthentic activity …)". | Fake accounts and "automating inauthentic activity". | The account is the operator's own, registered with a mailbox they own, under their own name and profile. No rented numbers, no purchased mailboxes, no bulk queue beyond what the operator can supervise. |
| **Google** | [Google Terms of Service](https://policies.google.com/terms), read 2026-12-05: the "Don't abuse our services" section names "using automated means to access content from any of our services in violation of the machine-readable instructions on our web pages (for example, robots.txt …)". | Automated access that ignores the site's own instructions, and scraping. | No scraping and no automated access to Google's web surfaces. The only Google surface the tool touches is IMAP, with the operator's own address and an app password they created. |
| **Twitch** | [Twitch Terms of Service](https://www.twitch.tv/p/en/legal/terms-of-service/), read 2026-12-05, section on prohibited conduct: not to "access any website, server, software application, or other computer resource owned, used, and/or licensed by Twitch … by means of any robot, spider, scraper, crawler, or other automated means for any purpose". | Automated access of any kind, "for any purpose". | **Twitch is out of scope.** The browser layer must refuse a Twitch host rather than attempt a signup. This is the one platform where the answer is "no". |

X and Microsoft allow an operator to act on their own account; the line is inauthentic or bulk
activity. Google's terms are about access method. Twitch prohibits the method itself, which is why it
is the only platform on the list with a hard "no".

## The stop list

Anything in this table means the assistant **pauses and tells the operator**. None of them is a
prompt to try harder, and none has a workaround in the tree.

| Signal | Why it stops | What the assistant does |
| --- | --- | --- |
| A rate limit or a "slow down" page | The platform has said no | Pauses with `E-SESSION-LOST` or the page's own message; the operator decides whether to wait |
| A new-device or unusual-location check | The platform wants a human | Hands the page over (`E-CHALLENGE-PRESENT`); never answers for the operator |
| Phone verification | A number must be the operator's own | Pauses and asks the operator to type their own number; rented numbers are out of scope |
| Identity or age verification | A legal identity check | Stops the run; there is no automated path |
| A CAPTCHA | Per [ADR-0005](adr/0005-captcha-solving-extension.md) | `manual` by default; `auto` only as a saved, budgeted, visible setting the operator switched on |
| A "suspicious activity" interstitial | The account is being reviewed | Pauses and records the page state; the operator reads it |

## The reviewer checklist

Four yes/no questions for any pull request that touches the browser layer. Paste them into the
review.

1. **Is the window visible and headed for the whole run?** A `--headless`, an off-screen position or
   a hidden tab is a no. See [SAFETY.md](SAFETY.md).
2. **Does every step wait for a fresh operator action?** One confirmation must not cover two moves;
   see [CONSENT.md](CONSENT.md). A retry loop, a timeout used as consent, or a "confirm all" button is
   a no.
3. **Is every refusal reported rather than worked around?** A rate limit, a device check, a phone
   prompt or a CAPTCHA must produce one of the codes in [FAILURES.md](FAILURES.md) and hand the page
   over.
4. **Is the platform still on the allowed list?** A PR that adds Twitch, a rented number, a proxy
   rotation, or a second account for the same person is closed with a link to this page.

If any answer is "no", the change does not land, regardless of how well it works.

## Keeping this page honest

- Policies change. Every claim above carries the date it was read, and the quarterly review updates
  it or removes it.
- A claim that cannot be re-checked from the linked page is deleted, not softened.
- This page never says "compliant", "approved" or "allowed by <platform>". It says what the page
  said, and what this project chose to do about it.

# Marketing rules

What every post, video, caption and slide must get right before it goes out, for every brand. Read this before writing anything that
mentions a product, a price or the word "free".

These are UK rules, read on 22 December 2026. This is a working checklist, not legal advice. Other countries have their own rules.

## Do they apply to us?

Yes. Posts on our own accounts count as advertising when they are directly connected with supplying a product or service, even when
nobody paid to place them. The ASA names a brand's X feed, Facebook page, Instagram profile and YouTube channel
([ASA: own websites and social media](https://www.asa.org.uk/advice-online/remit-own-websites.html)).

- **CAP Code**: the advertising rules, enforced by the ASA. [Section 2](https://www.asa.org.uk/type/non_broadcast/code_section/02.html)
  and [section 3](https://www.asa.org.uk/type/non_broadcast/code_section/03.html).
- **Digital Markets, Competition and Consumers Act 2024**: the law, in force since 6 April 2025.
  [Section 227](https://www.legislation.gov.uk/ukpga/2024/13/section/227) covers leaving out what people need to know to decide.
  [Section 230](https://www.legislation.gov.uk/ukpga/2024/13/section/230) covers what must be there once a product and its price are shown.
  The CMA's guidance is [CMA207](https://www.gov.uk/government/publications/unfair-commercial-practices-cma207/unfair-commercial-practices).

## The rules

| Rule | What it means here | Source |
|---|---|---|
| Don't mislead | Judge the whole impression, not each line. True lines can still mislead together | CAP 3.1 |
| Don't leave out what matters | If a feature needs a paid plan, say so and say the price, in the same post | CAP 3.3, Act s.227 |
| Say the limits | Badge, ads, delays, a platform that isn't live yet, anything else they have to buy | CAP 3.9 |
| Make the limits clear | On screen next to the claim, and readable. Not only in the footer, the caption or behind a link | CAP 3.10 |
| "Free" means free | Never put "free" beside a paid feature without saying which is which. If a subscription is needed, say so clearly | CAP 3.23, 3.24, [ASA: use of "free"](https://www.asa.org.uk/advice-online/use-of-free.html) |
| Show the whole price | Include every charge people can't avoid, and how often they pay: "£5 a month" | CAP 3.17, 3.18, Act s.230 |
| Have the proof first | Hold the evidence before the post goes out, for anything that can be checked | CAP 3.7 |
| Only real reviews | No invented quotes, users or numbers. Get permission for a testimonial | CAP 3.44, 3.47, 3.50 |
| Be open that it's ours | Never pose as a customer or a neutral reviewer of our own product | CAP 2.1, 2.3 |

## Each short stands alone

A short is seen without the rest of the video. If a picture mentions a paid feature, the price must be in **that** picture and in **its** caption.

## CreatrGrid: what must be said

Check the prices in the product (`plans.ts` in the CreatrGrid repo) before every batch. Read `origin/main` after a `git fetch`: the copy on disk can be weeks old.

| If a post mentions | It must also say |
|---|---|
| Your own web address or domain | £5 a month (Creator plan) or more, **and** the address itself is bought separately |
| Connecting a domain | It takes two DNS records (TXT and CNAME), not one |
| Free, or free to start | The page is on our address, with the CreatrGrid badge and our ads |
| No badge, or no ads | £3 a month (Starter plan) or more |
| Click analytics | £7 a month (Pro plan) |
| It updates itself | Not "instantly" or "straight away": every 6 hours on Free, hourly on Starter. Instant sync is Pro only |
| Which platforms connect | YouTube, TikTok and Twitch. Not Instagram, until it is live. So not "every platform" either |

Right: "Your own web address is £5 a month. You buy the address separately."

Wrong: "Own your web address. Free to start."

## The other brands

- **AdoptDontShop**: free for adopters, but rescues can charge an adoption fee, so never say adopting is free. Never show a stock animal as one
  that can be adopted. Say it hasn't launched if a post sounds as if people can use it now. The beta costs rescues nothing. A free plan comes after it, but its limits aren't final: don't give numbers yet.
- **Wellyboot Games**: Muck In isn't out. No release date, no price, and nothing shown as finished that isn't in the game. Playtests happen whenever a new version is out: name the version and send people to the Discord, never a date.
- **ideaSquared**: a result needs its figure and where it came from.

## Before it goes out

- [ ] Is every paid thing next to its price, on screen?
- [ ] Is "free" only on what is free, with its limits beside it?
- [ ] Is there anything else they'd have to buy? Say it.
- [ ] Does each short still pass on its own?
- [ ] Does it work today, in the live product?
- [ ] Is there proof for every claim?

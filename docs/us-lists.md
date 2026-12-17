# 🏛️ US government lists that name companies

### Which lists does the origin report check, and what are they?

Apart from the country lists, the `origin` report checks five US government lists that name
companies. Each is published by a US agency; sdklens keeps only the entries linked to a company
in its registry, with the source and the day it was read.

| List | Kept by | Legal basis | What it is |
|---|---|---|---|
| Entity List | Commerce Department, Bureau of Industry and Security | [15 CFR Part 744, Supplement No. 4](https://www.ecfr.gov/current/title-15/subtitle-B/chapter-VII/subchapter-C/part-744/appendix-Supplement%20No.%204%20to%20Part%20744) | Foreign parties to which exporting, re-exporting or transferring items subject to the Export Administration Regulations needs a licence. The requirement concerns items going to the listed party; it does not by itself forbid buying from it or using its products. Entries are added by rules in the Federal Register. A 2025 rule that would also apply these restrictions to companies owned 50 percent or more by listed parties ([90 FR 47201](https://www.federalregister.gov/d/2025-19001)) is suspended through January 10, 2027 ([91 FR 70789](https://www.federalregister.gov/d/2026-22793), read 2026-12-03); sdklens does not apply it |
| Covered List | Federal Communications Commission | Secure and Trusted Communications Networks Act of 2019; [47 CFR 1.50002](https://www.ecfr.gov/current/title-47/section-1.50002) | Communications equipment and services found to pose an unacceptable national security risk. It names equipment and services, often by the company that makes them ([fcc.gov](https://www.fcc.gov/supplychain/coveredlist)). A named producer or provider includes its subsidiaries and affiliates, and some entries cover whole classes of foreign-produced equipment (list as updated August 20, 2026, [DA 26-870](https://docs.fcc.gov/public/attachments/DA-26-870A1.pdf), read 2026-12-03) |
| SDN List | Treasury, Office of Foreign Assets Control (OFAC) | 31 CFR Chapter V | People and companies whose property and interests in property under US jurisdiction are blocked under a sanctions programme; US persons are generally prohibited from dealing with them unless OFAC authorises it. Companies owned 50 percent or more by blocked persons are blocked too (OFAC's 50 Percent Rule), even when not listed; sdklens does not apply that rule |
| Non-SDN lists | Treasury, OFAC | 31 CFR Chapter V | OFAC's other lists, each with narrower restrictions that do not block property. The Non-SDN Chinese Military-Industrial Complex Companies List (tag CMIC-EO13959) restricts US persons from buying or selling publicly traded securities of the listed companies; the [Sectoral Sanctions Identifications List](https://ofac.treasury.gov/other-ofac-sanctions-lists) (tag UKRAINE-EO13662) names persons in sectors of the Russian economy, and the directive named in each entry says which dealings with that person are prohibited |
| Section 1260H list | Defense Department | [Section 1260H of Pub. L. 116-283](https://www.federalregister.gov/documents/2026/06/10/2026-11571/notice-of-availability-of-designation-of-chinese-military-companies), as amended | Companies the department has determined to be "Chinese military companies" operating in the United States (list of June 10, 2026, read 2026-12-15). Other laws limit what the department itself may buy from them. It does not by itself forbid using their software. Several listed companies dispute their listing, and the report shows what each says |

OFAC's lists can be searched at [sanctionssearch.ofac.treas.gov](https://sanctionssearch.ofac.treas.gov/).

### How does sdklens decide that a company is on a list?

It never matches names. A company in the registry is tied to a list entry only by a written,
hand-written link (in `us_lists.toml`), with its own sources and a statement of why the
listed party and the company are the same: for example the OFAC entry gives the company's
registration number or LEI, or the Entity List entry gives the company's registered street
address. The Section 1260H list gives only names, so there the company's own filing must say it
is the listed party (Tencent, Alibaba, Baidu), or the entry must state a parent and subsidiary that
the companies' own report confirms (Huawei), or the listed name must be letter for letter the
name of another US list entry already tied to the company by a registration number (Hikvision and
CETC, by their OFAC entries). When that is not clear, there is no link, even if the names look alike. For example,
the Entity List entry "Megvii Technology" is not linked to Beijing Megvii Technology Co., Ltd.
(the listed addresses differ from the company's), and OFAC's "LIMITED LIABILITY COMPANY
YOOMONEY" entry is not linked to the YooKassa operator NBCO YooMoney LLC (the entry gives a
different registration number).

So a company missing from the report may still be on a list. Check the lists yourself when it
matters.

A company is checked when current facts name it as the SDK's owner, parent, ultimate parent,
data controller or publisher. When that role is given only for a region or for one company
(for example a contracting entity for Chinese-mainland accounts only), the sentence says so,
and it names the source and date the role rests on. The result is shown in its own section and
never changes the owner-chain country status.

### What does it mean if a company appears on a list?

The report says only which list names the company and how ("The owner's parent, X, appears on
the OFAC non-SDN Consolidated Sanctions List as 'Y' (OFAC record 32087; programs CMIC-EO13959;
listed 2021-06-03)"). Appearing on a list does not by itself mean that using an SDK is
unlawful: each list has its own rules about what it restricts, and whether any of them apply
depends on your facts. This is not legal advice; ask someone who knows these rules.

Choose the lists with `--us-lists` or `us_lists` in `sdklens.toml`
([configuration.md](configuration.md)).


# Clarity site research brief (for a Block-to-Buyer Matcher)

- **Source:** clarity.com public pages and its two disclosure PDFs, read on 27 November 2026.
- **Purpose:** concrete operational facts for designing a Sales & Trading agent that matches incoming blocks of private stock to institutional buyers.
- **Wording:** facts are paraphrased closely from the site, not copied. Words in quotation marks are Clarity's own names and labels. For exact legal wording, open the linked page.
- **"Not stated"** means the public site does not say. The logged-in platform (app.clarity.com) was not read.

---

## 0. Five facts that should shape the design

Each item is a fact from the site, followed by a design inference that is mine, not Clarity's.

1. **Fact:** the platform does not auto-match. Orders are non-binding indications of interest, and a user must respond to an order for anything to happen. **Inference:** a matcher fills a real gap, but it should suggest, not execute.
2. **Fact:** Clarity says it makes no investment recommendations; its services are limited to introducing buyers and sellers. **Inference:** the agent's output should go to a rep and describe a buyer's stated interest, never read as advice to a customer.
3. **Fact:** the standard minimum transaction is US$25,000. Some funds set a higher minimum.
4. **Fact:** one sell indication can match several buyers, and each match is a separate transaction. **Inference:** splitting a block across buyers fits how the platform already works.
5. **Fact:** reps are paid partly on fees from deals they facilitate, and the firm discloses this as a conflict. **Inference:** a matcher that records why it ranked each buyer supports that disclosure.
6. **Fact:** the careers page has a "Sales and Trading" department, with Institutional Sales and Private Capital Solutions roles, and a Salesforce Developer under Sales Operations. **Inference:** rep-facing records are probably Salesforce-shaped.

---

## 1. Product lines and deal structures

### Transaction types supported

| Type | What the site says | Source |
|---|---|---|
| Direct secondary share transfers | Negotiated transactions in shares of issuers that allow direct secondary trading. Called "Direct investments". | /private-market-access |
| Fund investments (SPVs) | Clarity packages primary and secondary opportunities into funds. The fund holds the issuer's shares, or an interest in another fund that does. Called "Fund investments"; the funds are "Clarity Investments funds" or "Private Funds". | /private-market-access, Form CRS |
| Primary capital | Institutional capital raised for issuers at terms the issuer sets. Branded "FounderForward Capital™": after a lead investor sets the price, Clarity supplies minority capital with one line on the cap table and no special rights. | /primary-secondary-capital, /perspectives/introducing-founderforward-capital |
| Executive and employee sales | Negotiated secondary sales run for the issuer. | /primary-secondary-capital |
| Investor liquidity | Replacing early investors with later-stage and crossover funds. | /primary-secondary-capital |
| Tender offers | Structured liquidity programs for employees and investors. Four stages: setup, onboarding, execution, settlement. | /shareholder-liquidity-management, /for-law-firms |
| Share buybacks | Company-led repurchase programs. | /shareholder-liquidity-management |
| Centralized trade management | Approvals, documentation, option exercise, transfer fees and settlement handled for the issuer. | /shareholder-liquidity-management |
| SPV ownership tracking | Tracks beneficial ownership of SPVs on an issuer's cap table; lets the issuer approve indirect transfers. | /shareholder-liquidity-management |
| LP and SPV resale | Resale of fund interests; Clarity secures the fund manager's approval. | /gp-lp-liquidity |
| GP-led transactions | Tender offers and continuation vehicles for funds. | /gp-lp-liquidity |
| Cashless exercise | The buyer funds the exercise cost and taxes; exercise and sale close one after the other. Also called "simultaneous exercise and close". | /guides/who-can-buy-and-sell-private-company-stock |
| Execution and settlement only | Offered for transactions Clarity did not broker, at no fee. | Form CRS |
| Placement services | Introductory, marketing and placement services for a customer's securities, under a "Placement Schedule". Fees are a percentage of what an "Introduced Investor" pays during a "Tail Period". The customer can give a "Restricted List" of investors who do not count. Clarity affiliates may form funds to aggregate demand. | /placement-terms |
| Forward contracts | Not found on any page scanned. | |

### Funds in more detail

- The **funds Marketplace** offers single-asset and multi-asset funds. Some are managed by Clarity Investments, some by Clarity partners, some by external managers.
- Clarity Investments funds charge no management fee or carried interest. Investors pay transaction fees at the initial investment and on resales or distributions.
- Single-asset funds generally have "unit-share parity": one fund unit corresponds to one share.
- A fund interest can be resold on the platform after a minimum holding period (length not stated).
- Funds can be bought through an IRA.
- The CEO states that about 70% of SPV listing requests Clarity reviews do not reach the market, and that Clarity does not facilitate a share transfer without the company's approval.

### Named products and entities

- **Clarity platform / the Platform:** the online trading platform at app.clarity.com.
- **Institutional trading:** a "trading interface" for negotiated, anonymous transactions. The rebrand post lists a "dedicated institutional interface", a "funds marketplace", "institutional-grade trade execution", deeper market data and portfolio management as five new capabilities. No product name beyond that is given.
- **Clarity Investments:** the in-house investment arm and SEC-registered adviser. It sponsors funds and may itself buy in primary or secondary transactions. Claims 125 funds sponsored, 40+ unicorn investments, $2B+ assets under management.
- **LP/SPV marketplace:** fund interests and resale interests.
- **Advisor solutions:** for wealth advisors to source, sell or syndicate exposure.
- **Clarity QMS:** a "qualified matching service" that helps a fund keep its private partnership tax status.
- **ClarityPlus:** a tier for investors with US$500,000 or more in closed volume over the prior 12 months (details in section 3).
- **Collections:** curated groups of companies by theme, such as "Foundational AI". Visible after sign-up.
- **Partner solutions:** APIs for distribution and white labelling, execution and settlement, market data, and liquidity and transfer.
- **Clarity Liquidity Index (C50)** and **Clarity Price™** (section 4).

Sources: https://www.clarity.com/private-market-access · https://www.clarity.com/primary-secondary-capital · https://www.clarity.com/shareholder-liquidity-management · https://www.clarity.com/gp-lp-liquidity · https://www.clarity.com/partner-solutions · https://www.clarity.com/clarity-investments · https://www.clarity.com/for-law-firms · https://www.clarity.com/perspectives/hiive-is-now-clarity · https://www.clarity.com/perspectives/introducing-founderforward-capital

---

## 2. How matching and order flow work

### The sell side, step by step

1. Create an account. A person can register as "seller only" or as an "individual investor".
2. Add holdings. The seller then sees those company pages, current pricing and price history.
3. Place a **sell indication**: price per share, number of shares, and an expiry date.
4. The sell indication goes live. The seller sees interested buyers, with the price and size of their interest.
5. The seller proceeds at a buyer's stated size and price, or counters. The buyer can add the offer to their order or counter back.
6. A **match** happens when the buyer confirms the offer.
7. Both sign a **share transfer notice (STN)** on the platform. It is an agreement in principle, usually conditional on company approval rights such as ROFR.
8. The **Execution Services team** takes over: company approval, documents, settlement.

The seller can change price, quantity and expiry at any time.

### The buy side

- Buyers place a **buy indication**, also called a bid or an order. The site says a bid takes a few clicks and is anonymous.
- Buyers can keep a **watchlist** of companies and wait for sellers to appear.
- The general invest flow, for a company or a fund: register, choose a company or fund and sign documents, complete compliance checks and transfer funds, then close. The site says this can take as little as 30 days.
- For a fund specifically, the buyer places a **fund order**. Clarity reviews it and confirms it if it meets the fund's requirements and Clarity's "allocation priority policy". A Clarity representative then contacts the buyer. Most fund investments take 15 to 45 days from order to closing.

### Matching rules that are stated

- **Non-binding.** Every order is a non-binding indication of interest. Agreeing terms does not guarantee closing.
- **No automatic matching.** The Canadian disclosure says the platform does not match orders with one another automatically. A user must respond to an order.
- **Pairing.** The FAQ says Clarity pairs a sell indication with eligible buyers' interest, and shows it to the seller.
- **Partial fills.** One sell indication can match several buyers. The site's example splits 10,000 shares across three buyers as 3,000, 5,000 and 2,000. Each match is a separate transaction.
- **Anonymity.** Sell indications are anonymous. The seller's identity goes to the buyer only after the buyer accepts the offer.
- **Wide spreads.** The FAQ warns that the gap between ask and bid is often large and several counters are normal.
- **Order-book style display.** Company pages show highest bid, lowest ask, last match, total matches, match volume, live supply and live demand (values hidden until sign-up).
- **Institutional flow.** Described only as negotiated transactions done anonymously through the trading interface. How institutional indications reach reps is not stated.
- **"Block" is not a product term on the site.** A scan of 98 pages found it once, in a tender-offer guide, describing an outside investor who wants a large block of shares.

### Fields and constraints that matter for a match

| Field | What the site says |
|---|---|
| Company (issuer) | About 3,000 companies are tradable. They typically have a last-round valuation of at least US$500M; most exceed US$1B. A seller can request an unlisted company for review. |
| Price per share | Set by the seller; countered by buyers. |
| Number of shares | Set by the seller; can be split across buyers. |
| Expiry | Set by the seller on the sell indication. |
| Minimum size | Shares times asking price must be at least US$25,000. Some funds have a higher minimum; amounts not stated. |
| Share type | Common, preferred, vested options, RSUs. Options must be exercised before sale. RSUs draw fewer buyers and lower prices. Preferred may carry a liquidation preference. |
| Transaction type | Direct or fund. Recorded data notes that transaction type and share type are as the user stated and may not match final terms. |
| Need for exercise funding | A seller with unexercised options who needs funding should say so on the sell indication. |
| Buyer eligibility | Accredited investor required to buy. Some opportunities are limited to qualified purchasers. |
| Transfer restrictions | ROFR, company approval, "current employees only" rules, and outright bans. Some companies refuse all transfers. Some limit access to their cap table, which rules out direct ownership. |
| Buyer standing | ClarityPlus buyers carry a checkmark on their buy indications. |
| Jurisdiction | Clarity Capital acts only where registered. Canadian clients who are not "permitted clients" need a suitability check. |

### Closing

- **Timeline:** the site gives three figures. The seller guide says typically 45 to 60 days. The FAQ says 30 to 90 days from signing the STN. The buy page says as little as 30 days.
- **Company approval:** Clarity seeks it on the seller's behalf.
- **Funds flow:** through a "Reserve Account" at Wells Fargo. Sellers sign a letter of authorization and verify their bank account by micro-deposits. Fees are deducted from proceeds.
- **Documents:** standard-form agreements signed digitally; a share transfer agreement is usually needed, depending on the issuer.
- **Accounts:** Clarity opens no customer accounts and holds no securities.

Sources: https://www.clarity.com/guides/product-guide-seller-interface · https://www.clarity.com/guides/frequently-asked-questions-employee-shareholder · https://www.clarity.com/buy-and-sell-pre-ipo-stock · https://www.clarity.com/browse-companies/lambda-stock · https://www.clarity.com/relationship-disclosure.pdf · https://www.clarity.com/disclosures

---

## 3. Buyer and seller segments

### Buyers

| Segment | Eligibility and minimums | Source |
|---|---|---|
| Accredited individuals | Income over US$200,000 (US$300,000 joint) in each of the past two years, or net worth over US$1M excluding the home, or certain professional credentials. Declared at sign-up; some investments need documents (paystubs, W-2s, net-worth statement, advisor or CPA letter). KYC is required. Minimum US$25,000. | /guides/investing-in-pre-ipo-companies, accredited-investor guide |
| Qualified purchasers | More than US$5M in investments (US$25M for some entity types). Required for some opportunities. | /guides/who-can-buy-and-sell-private-company-stock |
| Institutions | Named types: VC funds, secondary funds, hedge funds, family offices, growth equity firms, crossover investors, later-stage funds. Institutional minimums: Not stated. | /guides/what-are-vc-secondary-transactions, /primary-secondary-capital |
| Ultra-high-net-worth individuals | Named alongside institutions and family offices as the demand pool for primary capital and fund liquidity. | /gp-lp-liquidity, FounderForward post |
| Wealth advisors and RIAs | Served through "Advisor solutions". | /private-market-access |
| Partner platforms | Investment platforms, digital brokerages and RIA channels, through APIs. | /partner-solutions |
| Clarity Investments | The firm's own investment arm may be a buyer. | /primary-secondary-capital |
| ClarityPlus members | US$500,000 or more in closed volume in the prior 12 months; upgraded automatically. Benefits: fund allocations ahead of other users, advanced charts, exports of up to a year of completed matches with price, size and share type, a checkmark on buy indications, events, and a monthly note from the Head of Marketplace. | /perspectives/clarityplus-a-new-level-of-market-access |
| Canadian "permitted clients" | Individuals with net financial assets of at least C$5M, or entities with net assets of at least C$25M. Others need a suitability determination. | Relationship Disclosure |

Scale claims: over 100,000 investors or potential buyers on the platform; 4,900+ GPs (as at 22 Sept 2026); 95% of tier-1 VCs "work with Clarity"; $2B+ in active orders.

### Sellers

- Founders, executives, and current and former employees are described as the largest group.
- Early investors: VC firms and angels who bought at early rounds.
- LPs and GPs selling fund interests.
- Non-accredited shareholders can sell: Clarity offers "limited sell-side brokerage services" to them, and they register as "seller only".

### How the reps' role is described

- **Public wording:** the "trading team" or "expert trading team", described as available whenever a customer needs support. The law-firm page describes a front-line team that runs the workflow.
- **After a match:** the "Execution Services team" contacts the seller and closes the deal.
- **After a fund order is confirmed:** a Clarity representative contacts the buyer with next steps.
- **Careers page:** a department named "Sales and Trading" lists these open roles: Associate Director, Institutional Sales; Senior Associate, Institutional Sales; Senior Analyst/Associate, Institutional Sales; Associate, Private Fund Solutions; Director and Vice President, Private Capital Solutions. A separate "Sales Operations" group lists a Salesforce Developer.
- **In disclosures:** reps are "financial professionals". They receive salary and stock options, plus a possible discretionary bonus that may include a percentage of the fees on transactions they facilitated.
- **Team names on the About page:** Institutional Markets, Marketplace, Transaction Services, Private Fund Solutions, Private Capital Solutions, Advisor Solutions, Clarity Investments. There is a Head of Institutional Markets (a co-founder) and a Head of Marketplace.
- **"Sales and Trading" appears only on the careers page**, as a department name. How reps choose whom to contact: Not stated.

Sources: https://www.clarity.com/about · https://www.clarity.com/guides/who-can-buy-and-sell-private-company-stock · https://www.clarity.com/guides/what-are-vc-secondary-transactions · https://www.clarity.com/guides/investing-in-pre-ipo-companies · https://www.clarity.com/guides/determining-if-you-are-an-accredited-investor-or-qualified-purchaser · https://www.clarity.com/perspectives/clarityplus-a-new-level-of-market-access · https://www.clarity.com/form-crs

---

## 4. Market data and signals

### Clarity Price™

- A model-derived indicative price estimate per security, calculated daily.
- It blends confirmed transactions with the midpoint of buy and sell indications, weighted towards buy indications.
- The blend is volume-weighted and time-decayed. The balance between transactions and indications depends on how often the security trades. Time decay is tuned to the trailing 90-day trading frequency.
- "Confirmed transactions" covers closed transactions and pending ones with agreed terms.
- It excludes investments in Clarity-affiliated funds.

### Clarity Liquidity Index (C50)

- An equal-weight price index of the 50 most liquid securities on the platform.
- Membership is set quarterly from a liquidity score: the number and volume of closed transactions in the 180 days before the reconstitution date.
- Level on 27 Nov 2026: 180.17, up 80.24% all time.
- Each member shows: rank and rank change, Clarity Price, 6-month trend and return, implied market cap, last round valuation, supply and demand.

### Per-company signals (company pages)

- Public: Clarity Price and its all-time change, last round, total raised, key investors, funding history with price per share.
- Behind sign-up: last match, highest bid, lowest ask, total matches, match volume, live supply, live demand.
- **Demand** is defined as the total dollar value of open buy orders, including unconfirmed orders for Clarity Investments funds. **Supply** is the total dollar value of open sell orders, including available funds.

### Other published signals

- "Most active" companies list with daily price moves.
- Reports: an annual "State of the Pre-IPO Market" and a company series called "The Liquidity Thesis".
- A private stock calculator.
- Headline figures (the site is inconsistent, so quote with the page):
  - $300M+ monthly transaction volume, six-month average
  - $6B+ closed volume
  - 15K+ and 17,000+ transactions
  - 400+ and 450+ issuers with a completed transaction
  - 147+ and "over 150" issuers managing liquidity
  - 61% and 65% of US decacorns traded
  - $1.6B in LP and SPV transactions

### Caveats the site attaches to its data

Prices are estimates, may rest on a small number of orders and matches, are not verified, and should not be the basis of a decision.

Sources: https://www.clarity.com/clarity-liquidity-index · https://www.clarity.com/browse-companies · https://www.clarity.com/browse-companies/lambda-stock · https://www.clarity.com/insights · https://www.clarity.com/

---

## 5. Regulatory and compliance language

All paraphrased; open the links for exact text.

### Entities

- **The Clarity Group Limited (TCGL):** the parent. All others are wholly owned subsidiaries.
- **Clarity Capital Limited:** SEC-registered broker-dealer, member of FINRA and SIPC, operator of an SEC-registered Alternative Trading System (ATS). Also a registered Exempt Market Dealer in Canada, operating as Clarity Securities Limited in Alberta and British Columbia. BrokerCheck firm number 316580.
- **Clarity Investment Management Inc. ("Clarity Investments"):** SEC-registered investment adviser that advises the funds.
- **Clarity Fund Administration Inc.:** administrative services for the funds.

### Limits on the service

- **Non-binding indications of interest:** no guarantee of a match, a completed transaction, or timing.
- **No advice, monitoring or authority:** no investment recommendations, no monitoring of investments, no discretionary authority. The customer makes every decision.
- **Self-directed:** the firm says it cannot help a customer decide what to invest in or how much. Its services are limited to introducing buyers and sellers.
- **Limited offerings:** brokerage only for a limited list of securities, which may change.
- **No customer accounts.**
- **Regulation Best Interest:** the page explains Reg BI, then states the firm and its financial professionals give no investment advice or recommendations.
- **Form CRS answer on recommendations:** one direct quote, "Clarity does not provide recommendations."
- **Disciplinary history:** the Form CRS answers no.

### Fees

- Commission as a percentage of the transaction, charged only on a closed transaction.
- Direct transactions: the seller pays. Highest seller rate 5.75%, falling for transactions over US$500,000.
- Where a buyer commission applies (typically funds): highest rate typically 4.85%, falling over US$250,000.
- Certain Private Funds: 7.5%.
- A fee is also charged if a ROFR purchase is triggered by an offer received through Clarity. No fee if the company blocks the transfer.
- Execution and Settlement Services alone: no fee.
- The public page says Clarity never charges carry or management fees. The disclosures add that some Private Funds do charge management fees or carried interest; investors pay those to the fund or its sponsor, not to Clarity.

### Rules for communications sent by reps

From the "Electronic communications disclosure" page, which matters for any drafted rep email:

- Clarity may monitor all email through its network, and all email to or from its network is retained.
- Nothing in a Clarity communication is to be read as a recommendation or as investment, tax or legal advice.
- Communications carry a risk statement: private securities are speculative and illiquid, brokerage fees apply, and they suit only investors who can bear a total loss.
- Clarity states no affiliation with the issuers mentioned, and that information about an offering is not complete.

### Placement terms that touch matching

- Clarity distributes only materials the customer has authorized ("Approved Materials").
- The customer handles its own KYC, customer identification and anti-money-laundering checks on an Introduced Investor; Clarity handles its own.
- Clarity completes due diligence on the customer and the securities before providing the service.

### Conflicts the firm discloses

- It earns more as transaction count and size rise, and has a particular incentive towards affiliated funds.
- Financial professionals' pay may include a share of fees they generate.
- Staff and their families may place indications and invest in Clarity funds through the same platform, with pre-clearance and limits. Part of each fund's allocation is reserved for them. They may see platform activity other investors cannot.
- Referral partners share fees; the Chief Compliance Officer approves each arrangement type.
- Fees may also be earned from issuers.
- Interest may be earned on settlement funds held overnight.

### Risk language used throughout

Private securities are speculative and illiquid and can lose their whole value; information is limited and unverified; transfer restrictions, including ROFR and company approval, can stop a deal after terms are agreed; no IPO or other liquidity event is assured.

### Standard footer on content

Informational and educational only; not a research report; not an offer, solicitation or recommendation; not a prediction of future performance.

### Rules named on the site

Regulation Best Interest, Form CRS, SEC accredited investor and qualified purchaser definitions, KYC, customer identification and anti-money-laundering checks, the Canadian "permitted client" suitability rule, and Section 409A (valuation). **FINRA Rules 2210 and 3110 and SEC Rule 17a-4 were not found by name on any of the 98 pages scanned.**

Sources: https://www.clarity.com/disclosures · https://www.clarity.com/form-crs · https://www.clarity.com/relationship-disclosure.pdf · https://www.clarity.com/communication-disclosure · https://www.clarity.com/placement-terms · https://www.clarity.com/perspectives/a-note-on-anthropics-latest-share-transfer-guidance · https://brokercheck.finra.org/firm/summary/316580

---

## 6. Terminology to use

| Term | Meaning on the site |
|---|---|
| Sell indication | A seller's order: price per share, quantity, expiry. |
| Buy indication | A buyer's order. Also "bid" or "order". |
| Indication of interest | The legal status of every order: non-binding. |
| Match | Created when the buyer confirms the seller's offer. One match is one transaction. |
| Offer / counter | The negotiation steps between a seller and a buyer. |
| STN (share transfer notice) | The agreement in principle signed on the platform after a match. |
| ROFR (right of first refusal) | The company's or its investors' right to buy at the matched price. |
| Issuer | The private company whose securities trade. |
| Closed transaction | A settled deal. "Confirmed transactions" also includes pending ones with agreed terms. |
| Execution and Settlement Services | The closing service; also "Execution Services team". |
| Direct investment / fund investment | Buying shares themselves, or buying an interest in a fund (SPV) that holds them. |
| Clarity Price™ | The daily indicative price estimate. |
| Clarity Liquidity Index (C50) | The index of the 50 most liquid securities. |
| Live supply / live demand | Dollar value of open sell orders and open buy orders. |
| Highest bid / lowest ask / last match | The order-book figures on a company page. |
| Last round valuation / implied market cap / PPS | Company valuation fields; PPS is price per share. |
| Accredited investor / qualified purchaser | The two buyer eligibility levels. |
| Seller only / individual investor | The two individual account types. |
| ClarityPlus | The high-volume investor tier. |
| Watchlist | A buyer's list of companies they are waiting on. |
| Fund order | A buyer's order for a fund, confirmed under the "allocation priority policy". |
| Single-asset fund / multi-asset fund | The two fund shapes on the funds Marketplace. |
| Unit-share parity | One fund unit corresponds to one share. |
| Introduced Investor / Restricted List / Tail Period | Placement-service terms: an investor Clarity introduced, investors excluded, and the fee window. |
| Cashless exercise | Exercise funded by the buyer and closed with the sale. |
| Liquidity program / tender offer | Issuer-run sale programs. |
| Institutional Markets / Marketplace | The two trading-side team names on the About page. |
| Late-stage venture, pre-IPO, decacorn | How the site describes the companies it covers. |

Sources: https://www.clarity.com/guides/key-terms-for-selling-private-stock · https://www.clarity.com/guides/product-guide-seller-interface · https://www.clarity.com/clarity-liquidity-index · https://www.clarity.com/about

---

## 7. What was and was not read

**The site map:** the sitemap lists 3,241 pages. 3,143 are per-company market pages; 98 are everything else.

**Read in full or in large part:** home; the five solutions pages; buy and sell page; Clarity Investments; For law firms; About; Browse companies and one company page (Lambda); Clarity Liquidity Index; Insights index; Guides index and ten guides (selling, FAQ, key terms, eligibility, secondaries, investing, accreditation, Clarity funds); the rebrand, ClarityPlus, FounderForward and Anthropic-guidance posts; Disclosures; Form CRS; Relationship Disclosure; the start of Placement Terms and of the communications disclosure.

**Keyword-scanned only:** all 98 non-company pages, for "block", "Sales and Trading", "forward contract", the three rule numbers, "help center", minimums and institutional terms.

**Not read:** the logged-in platform; the other 3,142 company pages; Privacy Policy; Press kit; trust.clarity.com; the tender-offer guides and hub; the SPV article series; the Kraken case studies; the individual Insights reports; the Execution and Settlement Services terms; the rest of the Placement Terms; the index methodology page.

**No Help Center was found.** The closest is the employee-shareholder FAQ guide.

**Not found on any page read or scanned:** institutional ticket minimums; how institutional indications are routed to reps; forward contracts; specific fund minimums; the fund holding period; the full tiered fee schedule (the site says it is on the platform).
